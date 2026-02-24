import io
import os
import re
import json
import time
import requests
import yaml
import jwt
import config
from common import utils
from datetime import datetime, timedelta, timezone
from minio import Minio
from pathlib import Path

class CompinAuditor:
    def __init__(self):
        # 适配统一配置，去除协议头解析 Host
        endpoint = config.MINIO_ENDPOINT.replace("http://", "").replace("https://", "").rstrip("/")
        host = endpoint.split("/")[0] if "/" in endpoint else endpoint
        self.minio_client = Minio(
            host,
            access_key=config.MINIO_ACCESS_KEY,
            secret_key=config.MINIO_SECRET_KEY,
            secure=config.MINIO_SECURE
        )

        self.issue_cache = {}
        self.commit_cache = {}
        self.http_timeout = 12
        self.max_issue_body_chars = 700
        self.max_diff_chars_per_file = 2200
        self.max_files_in_snippet = 5
        self.scan_all_branches = True

        self.github_org = os.getenv("GITHUB_ORG", "Computing-in-Network")
        self.github_api = os.getenv("GITHUB_API_URL", "https://api.github.com")
        self._app_token = None
        self._app_token_expires_at = 0
        self.github_token = self._resolve_github_token()
        self.headers = {
            "Authorization": f"Bearer {self.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        # 加载 GCP 脚本的配置，以获取其 MinIO 桶名称
        gcp_config_path = os.path.expanduser("~/gcp/gcp/.gcp/config.yaml")
        gcp_global_config_path = os.path.expanduser("~/.gcp/config.yaml") # 检查全局配置
        gcp_loaded_config = {}
        if os.path.exists(gcp_config_path):
            with open(gcp_config_path, "r") as f:
                gcp_loaded_config = yaml.safe_load(f)
        elif os.path.exists(gcp_global_config_path): # 否则尝试加载全局配置
            with open(gcp_global_config_path, "r") as f:
                gcp_loaded_config = yaml.safe_load(f)
        
        self.gcp_minio_bucket = gcp_loaded_config.get("storage", {}).get("bucket", "research-evidence")

    def _resolve_github_token(self):
        """
        支持两种身份来源：
        1) 环境变量/配置中的 PAT
        2) GitHub App（安装令牌）
        """
        auth_mode = (
            os.getenv("GITHUB_AUTH_MODE")
            or getattr(config, "GITHUB_AUTH_MODE", "pat")
        ).strip().lower()

        pat_token = (
            os.getenv("GITHUB_TOKEN")
            or getattr(config, "GITHUB_TOKEN", None)
            or os.getenv("GITEA_TOKEN")
            or getattr(config, "GITEA_TOKEN", None)
        )
        if auth_mode != "app" and pat_token and not str(pat_token).strip().startswith("GITHUB_APP_"):
            return pat_token

        if auth_mode == "app":
            app_id = str(getattr(config, "GITHUB_APP_ID", "")).strip()
            installation_id = str(getattr(config, "GITHUB_APP_INSTALLATION_ID", "")).strip()
            if app_id and installation_id:
                app_token = self._get_github_app_installation_token(app_id, installation_id)
                if app_token:
                    return app_token

            if pat_token and not auth_mode == "app_only":
                print("[-] GitHub App 配置不完整，回退到 PAT")
                return pat_token
            raise RuntimeError("GitHub App 配置不完整：请设置 GITHUB_APP_ID、GITHUB_APP_INSTALLATION_ID 和私钥。")

        app_id = str(getattr(config, "GITHUB_APP_ID", "")).strip()
        installation_id = str(getattr(config, "GITHUB_APP_INSTALLATION_ID", "")).strip()
        if app_id and installation_id:
            app_token = self._get_github_app_installation_token(app_id, installation_id)
            if app_token:
                return app_token

        raise RuntimeError("GitHub API token 配置缺失：请设置 GITHUB_TOKEN，或配置 GITHUB_APP_ID + GITHUB_APP_INSTALLATION_ID + 私钥。")

    def _load_github_app_private_key(self):
        key_text = getattr(config, "GITHUB_APP_PRIVATE_KEY", None)
        if isinstance(key_text, str) and key_text.strip():
            return key_text.strip()

        key_path = (
            os.getenv("GITHUB_APP_PRIVATE_KEY_PATH")
            or getattr(config, "GITHUB_APP_PRIVATE_KEY_PATH", "")
        ).strip()
        if not key_path:
            return ""

        candidate_paths = []
        p0 = Path(key_path).expanduser()
        candidate_paths.append(p0)
        if p0.is_absolute():
            # 常见的写法是把私钥放在仓库根目录或当前执行目录
            candidate_paths.append((Path(__file__).resolve().parent.parent / p0.name))
            candidate_paths.append((Path.cwd() / p0.name))
        else:
            # 兼容相对路径
            candidate_paths.append((Path(__file__).resolve().parent.parent / p0))
            candidate_paths.append((Path.cwd() / p0))

        for candidate in candidate_paths:
            if os.path.exists(candidate):
                try:
                    with open(candidate, "r", encoding="utf-8") as f:
                        return f.read().strip()
                except Exception as e:
                    print(f"[-] 读取 GitHub App 私钥失败: {candidate} ({e})")
                    return ""

        print(f"[-] GitHub App 私钥文件不存在: {key_path}")
        if candidate_paths:
            print(f"[-] 已尝试路径: {', '.join(str(p) for p in candidate_paths)}")
        return ""

    def _generate_app_jwt(self):
        private_key = self._load_github_app_private_key()
        if not private_key:
            return ""

        now = int(time.time())
        app_id = getattr(config, "GITHUB_APP_ID", 0)
        if isinstance(app_id, str):
            app_id = app_id.strip()
        payload = {
            "iat": now - 60,
            "exp": now + 540,
            "iss": int(app_id or 0)
        }
        try:
            app_jwt = jwt.encode(payload, private_key, algorithm="RS256")
            if isinstance(app_jwt, bytes):
                app_jwt = app_jwt.decode("utf-8")
            return app_jwt
        except Exception as e:
            print(f"[-] 生成 GitHub App JWT 失败: {e}")
            return ""

    def _parse_github_time(self, time_str):
        try:
            dt = datetime.fromisoformat(time_str.replace("Z", "+00:00"))
            return int(dt.timestamp())
        except Exception:
            return int(time.time()) + 300

    def _get_github_app_installation_token(self, app_id, installation_id):
        if self._app_token and time.time() < self._app_token_expires_at - 60:
            return self._app_token

        app_jwt = self._generate_app_jwt()
        if not app_jwt:
            return ""

        url = f"{self.github_api.rstrip('/')}/app/installations/{installation_id}/access_tokens"
        headers = {
            "Authorization": f"Bearer {app_jwt}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        try:
            res = requests.post(url, headers=headers, timeout=self.http_timeout)
            if res.status_code != 201:
                print(f"[-] GitHub App 获取安装令牌失败: {res.status_code} {res.text[:200]}")
                return ""
            payload = res.json()
            token = payload.get("token", "")
            exp = payload.get("expires_at", "")
            if not token:
                print("[-] GitHub App 返回空 token")
                return ""
            self._app_token = token
            self._app_token_expires_at = self._parse_github_time(exp)
            return token
        except Exception as e:
            print(f"[-] GitHub App 获取安装令牌异常: {e}")
            return ""

    def _gh_get(self, path, params=None):
        """
        GitHub API 通用请求方法
        """
        url = f"{self.github_api.rstrip('/')}/{path.lstrip('/')}"
        try:
            res = requests.get(url, headers=self.headers, params=params, timeout=self.http_timeout)
            if res.status_code == 401:
                print("[-] GitHub API token 无效，请检查 GITHUB_TOKEN 或 GitHub App 配置")
                if self._app_token and (time.time() > self._app_token_expires_at - 60):
                    print("[-] 尝试刷新 GitHub App 安装令牌后重试一次...")
                    token = self._resolve_github_token()
                    self.headers["Authorization"] = f"Bearer {token}"
                    res = requests.get(url, headers=self.headers, params=params, timeout=self.http_timeout)
                    if res.status_code == 200:
                        return res
                return None
            if res.status_code == 403:
                print(f"[-] GitHub API 调用受限: {res.status_code} {res.text[:200]}")
                return None
            if res.status_code != 200:
                print(f"[-] GitHub API 异常: {url} -> {res.status_code} {res.text[:200]}")
                return None
            return res
        except Exception as e:
            print(f"[-] GitHub API 请求异常: {e}")
            return None

    def _gh_paginate(self, path, params=None):
        """
        支持 GitHub 分页的列表请求
        """
        params = dict(params or {})
        params.setdefault("per_page", 100)
        page = 1
        result = []

        while True:
            params["page"] = page
            res = self._gh_get(path, params=params)
            if not res:
                break

            try:
                page_items = res.json()
            except Exception:
                break
            if not isinstance(page_items, list):
                break

            result.extend(page_items)
            if "next" not in res.links or len(page_items) < params["per_page"]:
                break
            page += 1

        return result

    def get_all_staff(self):
        url = f'orgs/{self.github_org}/members'
        members = self._gh_paginate(url)
        return [m.get("login") for m in members if isinstance(m, dict) and "login" in m]

    def get_staff_from_recent_commits(self, repos, since_iso):
        """
        回退策略：当组织成员接口返回空时，从最近提交中提取作者名单。
        """
        authors = set()
        for repo in repos:
            for commit in self._fetch_commits_from_all_branches(repo, since_iso):
                if not isinstance(commit, dict):
                    continue
                author = self._author_name(commit)
                if author and author != "unknown":
                    authors.add(author)
        return sorted(authors)

    def get_active_repos(self):
        url = f'orgs/{self.github_org}/repos'
        repos = self._gh_paginate(url, params={"type": "all"})
        # 仅采集未归档且非空仓库
        return [r["name"] for r in repos if isinstance(r, dict) and not r.get("archived", False)]

    def _get_repo_branches(self, repo):
        """
        拉取仓库分支列表；用于扫描 all branches 时获取全量提交源。
        """
        path = f"repos/{self.github_org}/{repo}/branches"
        branches = self._gh_paginate(path, params={"per_page": 100})
        names = [b.get("name") for b in branches if isinstance(b, dict) and b.get("name")]
        if not names:
            return []
        return names

    def _fetch_commits(self, repo, since_iso, branch=None):
        """
        拉取仓库中某时间点后的提交（按分页）
        """
        path = f"repos/{self.github_org}/{repo}/commits"
        params = {"since": since_iso}
        if branch:
            params["sha"] = branch
        return self._gh_paginate(path, params=params)

    def _fetch_commits_from_all_branches(self, repo, since_iso):
        """
        从所有分支收集提交并去重，避免同一 SHA 在多个分支重复出现。
        """
        if not self.scan_all_branches:
            return self._fetch_commits(repo, since_iso)

        branch_names = self._get_repo_branches(repo)
        if not branch_names:
            return self._fetch_commits(repo, since_iso)

        commit_map = {}

        for branch in branch_names:
            branch_commits = self._fetch_commits(repo, since_iso, branch=branch)
            if branch is None:
                continue
            for c in branch_commits:
                if not isinstance(c, dict):
                    continue
                sha = c.get("sha")
                if not sha:
                    continue
                if sha in commit_map:
                    continue
                commit_map[sha] = c

        # 按提交时间倒序，便于审计展示
        def _commit_time(item):
            commit_dt = item.get("commit", {}).get("author", {}).get("date", "")
            if not commit_dt:
                return ""
            return commit_dt

        return sorted(commit_map.values(), key=_commit_time, reverse=True)

    def _extract_issue_ids(self, text, repo_name):
        """
        从提交信息中提取关联 issue，支持常见写法和 GitHub 链接
        """
        if not text:
            return []

        issue_re = re.compile(
            r"(?i)(?:(?:close|closes|closed|fix|fixes|fixed|resolve|resolved|resolves|ref|refs)\s*[:#]?\s*#(\d+))|(?:github\.com/[\w.-]+/[\w.-]+/issues?/\s*(\d+))",
            re.IGNORECASE
        )
        issues = set()
        for match in issue_re.finditer(text):
            for g in match.groups():
                if g:
                    issues.add(int(g))
        # 额外识别 "repo#123" 样式
        for match in re.finditer(rf"{re.escape(repo_name)}#(\d+)", text, re.IGNORECASE):
            issues.add(int(match.group(1)))
        return sorted(issues)

    def _is_issue_closed(self, repo, issue_number):
        """
        判断对应 issue 是否已闭环（closed）
        """
        key = f"{repo}:{issue_number}"
        if key in self.issue_cache:
            return self.issue_cache[key]

        endpoint = f"repos/{self.github_org}/{repo}/issues/{issue_number}"
        res = self._gh_get(endpoint)
        if not res:
            self.issue_cache[key] = None
            return None

        try:
            issue = res.json()
            if not isinstance(issue, dict):
                self.issue_cache[key] = None
                return None
            self.issue_cache[key] = issue.get("state") == "closed"
            return self.issue_cache[key]
        except Exception:
            self.issue_cache[key] = None
            return None

    def _get_issue_detail(self, repo, issue_number):
        """
        获取 Issue 的标题/正文/状态，供 AI 判定提交语义对齐
        """
        key = f"{repo}:{issue_number}"
        cached = self.issue_cache.get(f"detail:{key}")
        if isinstance(cached, dict):
            return cached

        endpoint = f"repos/{self.github_org}/{repo}/issues/{issue_number}"
        res = self._gh_get(endpoint)
        if not res:
            detail = {"state": "unknown", "title": "", "body": "", "html_url": ""}
            self.issue_cache[f"detail:{key}"] = detail
            return detail

        try:
            issue = res.json()
            if not isinstance(issue, dict):
                detail = {"state": "unknown", "title": "", "body": "", "html_url": ""}
            else:
                detail = {
                    "state": issue.get("state", "unknown"),
                    "title": issue.get("title", ""),
                    "body": issue.get("body", "") or "",
                    "html_url": issue.get("html_url", "")
                }
        except Exception:
            detail = {"state": "unknown", "title": "", "body": "", "html_url": ""}

        self.issue_cache[f"detail:{key}"] = detail
        return detail

    def _truncate(self, text, max_chars):
        if not text:
            return ""
        text = str(text).strip()
        if len(text) <= max_chars:
            return text
        return text[:max_chars - 3] + "..."

    def _get_commit_detail(self, repo, sha):
        """
        获取单次提交的详细文件变更（含 patch）
        """
        key = f"{repo}:{sha}"
        if key in self.commit_cache:
            return self.commit_cache[key]

        endpoint = f"repos/{self.github_org}/{repo}/commits/{sha}"
        res = self._gh_get(endpoint)
        if not res:
            self.commit_cache[key] = None
            return None

        try:
            detail = res.json()
            if not isinstance(detail, dict):
                detail = None
        except Exception:
            detail = None

        self.commit_cache[key] = detail
        return detail

    def _format_commit_diff(self, commit_detail):
        """
        抽取关键变更文本用于 AI 语义判断，避免携带全部 diff
        """
        if not commit_detail:
            return "未获取到提交详情"

        files = commit_detail.get("files") or []
        if not files:
            return "提交详情中未包含文件变更"

        snippets = []
        for f in files[: self.max_files_in_snippet]:
            name = f.get("filename", "unknown")
            status = f.get("status", "")
            patch = f.get("patch", "")
            patch_text = self._truncate(patch, self.max_diff_chars_per_file) if patch else "(二进制/无 diff 文本)"
            snippets.append(f"{name} ({status}):\n{patch_text}")

        if len(files) > self.max_files_in_snippet:
            snippets.append(f"... 已截断其余 {len(files) - self.max_files_in_snippet} 个文件")

        return "\n".join(snippets)

    def _judge_commit_issue_alignment(self, repo, commit_sha, issue_number, commit_msg, commit_detail):
        """
        用 AI 判断提交是否真正响应了对应 Issue
        """
        issue = self._get_issue_detail(repo, issue_number)
        diff_text = self._format_commit_diff(commit_detail)
        issue_body = self._truncate(issue.get("body", ""), self.max_issue_body_chars)
        prompt = f"""
请判断该提交是否是对该 Issue 的真实响应，输出严格 JSON：
{{
  "alignment": "MATCH|PARTIAL|MISMATCH|UNKNOWN",
  "score": 0-100,
  "reason": "一句中文理由（<=40字）"
}}

规则：
1) MATCH：提交修改与Issue目标直接对应且能满足其需求；
2) PARTIAL：有相关性，但只处理了部分点；
3) MISMATCH：提交与Issue目标无明显对应关系；
4) UNKNOWN：信息不足。

Issue:
编号: {issue_number}
标题: {issue.get("title","")}
状态: {issue.get("state","unknown")}
链接: {issue.get("html_url","")}
正文: {issue_body}

提交信息: {commit_msg}
提交diff摘要:
{diff_text}

只返回一个JSON对象，不要其他说明文字。
"""
        ai_response = utils.call_ai_model(prompt)
        if not ai_response:
            return {"alignment": "UNKNOWN", "score": 0, "reason": "AI返回空"}

        # 兼容模型可能返回 Markdown 或多行文本
        text = ai_response.strip()
        try:
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                payload = json.loads(text[start:end+1])
                alignment = payload.get("alignment", "UNKNOWN")
                score = payload.get("score", 0)
                reason = payload.get("reason", "")
                return {
                    "alignment": str(alignment),
                    "score": score,
                    "reason": reason.strip()
                }
        except Exception:
            pass

        # 降级解析：按关键词识别
        lowered = text.lower()
        if "match" in lowered and "mismatch" not in lowered:
            label = "MATCH"
        elif "partial" in lowered:
            label = "PARTIAL"
        elif "mismatch" in lowered or "not match" in lowered:
            label = "MISMATCH"
        else:
            label = "UNKNOWN"
        return {"alignment": label, "score": 0, "reason": self._truncate(text, 80)}

    def _author_name(self, commit):
        if commit.get("author") and commit["author"]:
            return commit["author"].get("login") or ""
        if commit.get("commit", {}).get("author", {}).get("name"):
            return commit["commit"]["author"]["name"]
        return "unknown"

    def collect_evidence(self, repo, since_iso):
        """
        每日新增提交 + Issue 闭环状态采集
        """
        evidence = f"### 仓库: {repo}\n"
        evidence += "提交作者 | Commit短哈希 | 关联Issue | Issue状态 | AI语义闭环 | 提交说明\n"

        commits = self._fetch_commits_from_all_branches(repo, since_iso)
        if not commits:
            evidence += "- 今日仓库无新增提交。\n"
            return evidence + "\n"

        for c in commits:
            sha = c.get("sha", "")[:7].lower()
            message = c.get("commit", {}).get("message", "").strip()
            summary = message.split("\n")[0] if message else "(empty message)"
            author = self._author_name(c)
            issues = self._extract_issue_ids(message, repo)
            commit_detail = self._get_commit_detail(repo, c.get("sha", ""))

            if not issues:
                status = "⚠️ 未关联Issue"
                issue_part = "无"
                semantic = "-"
            else:
                issue_parts = []
                semantic_parts = []
                all_closed = True
                for i in issues:
                    closed = self._is_issue_closed(repo, i)
                    if closed is True:
                        issue_state = "closed"
                    elif closed is False:
                        all_closed = False
                        issue_state = "open"
                    else:
                        all_closed = False
                        issue_state = "unknown"

                    issue_parts.append(f"#{i}:{issue_state}")
                    assess = self._judge_commit_issue_alignment(repo, c.get("sha", ""), i, message, commit_detail)
                    alignment = assess.get("alignment", "UNKNOWN")
                    score = assess.get("score", 0)
                    semantic_parts.append(f"#{i}:{alignment}({score})")

                if all_closed:
                    issue_status = "已闭环/待复核"
                else:
                    issue_status = "待闭环"

                issue_part = ", ".join(issue_parts)
                semantic = ", ".join(semantic_parts)
                if not issue_status:
                    issue_status = "unknown"

                if all_closed and all("MATCH" in p for p in semantic_parts):
                    status = "✅ 闭环通过"
                elif all_closed:
                    status = "⚠️ 关闭但语义不确定"
                else:
                    status = "❌ 未闭环"

            if len(summary) > 120:
                summary = summary[:117] + "..."
            issue_state_label = "无Issue"
            if issues:
                issue_state_label = issue_status
            evidence += f"- {author} | {sha} | {issue_part} | {issue_state_label} | {status} | {summary}\n"

        return evidence + "\n"

    def run_ai_audit(self, all_evidence):
        """生成详细的长篇审计报告"""
        report_date = datetime.now().strftime('%Y-%m-%d')
        prompt = f"""
        ### 你现在是 Compin 实验室的数字化审计长（Technical Auditor）。
        报告日期：{report_date}
        重要：请在正文标题/总表中使用以上日期，不要使用其他日期或历史日期。
        请根据以下证据，对今天所有仓库的提交进行逐条审计，输出：
        1) 每个提交者的提交情况；
        2) 提交是否有明确关联Issue；
        3) 关联 Issue 是否闭环（已 close）；
        4) 对存在未闭环的提交给出下一步建议。
        
        证据：{all_evidence}
        
        ### 提示词要求：
        1. 详细分析每个仓库的【新增提交】与【Issue 闭环】。
        2. 对于未关联Issue或未闭环提交，给出可执行建议。
        3. 总结今天的研发进展和关键发现。
        4. 语气专业、客观。
        5. 必须输出“用户贡献总表”：按每位提交者逐个给出一张 Markdown 表格（用户名一行一个），字段至少包括：
           - 该用户提交数
           - 关联Issue数
           - 已闭环Issue数
           - 未闭环Issue数
           - 本次高风险项（可简写）
        6. 如果用户无提交，在表内显示 0 并标注无新增提交。
        
        ### 输出格式:
        直接输出 Markdown 内容，无需 JSON 包裹。
        """
        # 调用重构后的工具函数
        return utils.call_ai_model(prompt)

    def condense_for_wps(self, full_report):
        """
        修正逻辑：强制一人一语，切换至温暖鼓励的语气。
        """
        prompt = f"""
        请根据以下审计报告，为Compin实验室成员撰写一份【今日日报速览】。此日报将用于手机端推送。
        今天日期：{datetime.now().strftime('%Y-%m-%d')}
        审计报告全文：
        {full_report}
        
        ### 日报简评要求:
        1. **聚焦核心**：提炼最关键的【研发进展】和【核心待办事项】。
        2. **积极肯定**：对有证据闭环、进展顺利的仓库或成员给予明确的肯定。
        3. **协作引导**：对证据缺失或验证滞后的情况，以建设性、鼓励和引导的方式提出建议，强调团队互助，共同解决问题。
        4. **语气温暖**：保持积极、向上、温暖的团队氛围。
        5. **简洁明了**：输出内容需精炼，适合在手机端快速阅读，总字数不超过300字。
        
        ### 输出格式:
        直接输出 Markdown 内容，无需 JSON 包裹。
        """
        return utils.call_ai_model(prompt)

    def save_and_archive(self, report):
        """
        双路存档：本地路径 + MinIO 临时签名链接
        """
        if not report: return None
        date_str = datetime.now().strftime('%Y-%m-%d')
        file_name = f"Audit-Report-{date_str}.md"
        
        local_dir = Path("/home/zyren/AIprojectwatch/local_reports")
        local_dir.mkdir(parents=True, exist_ok=True)
        with open(local_dir / file_name, "w", encoding="utf-8") as f:
            f.write(report)

        minio_key = f"day/{file_name}"
        try:
            data = report.encode('utf-8')
            self.minio_client.put_object(
                config.BUCKET_REPORT, minio_key, io.BytesIO(data), len(data), 
                content_type='text/markdown; charset=utf-8'
            )
            report_url = self.minio_client.presigned_get_object(
                config.BUCKET_REPORT, minio_key, expires=timedelta(days=7) 
            )
            return report_url
        except Exception as e:
            print(f">>> ⚠️ MinIO 操作失败: {e}")
            return None

    def save_to_local(self, report):
        """
        仅本地存档：写入 /home/zyren/AIprojectwatch/local_reports
        """
        if not report:
            return None

        date_str = datetime.now().strftime('%Y-%m-%d')
        file_name = f"Audit-Report-{date_str}.md"
        local_dir = Path("/home/zyren/AIprojectwatch/local_reports")
        local_dir.mkdir(parents=True, exist_ok=True)

        local_path = local_dir / file_name
        with open(local_path, "w", encoding="utf-8") as f:
            f.write(report)

        return str(local_path)

def run_audit():
    print("Initializing auditor...")
    auditor = CompinAuditor()
    
    print("Getting active repositories from GitHub...")
    repos = auditor.get_active_repos()
    print(f"Found {len(repos)} active repositories.")

    since_dt = datetime.now(timezone.utc) - timedelta(days=1)
    since_iso = since_dt.strftime('%Y-%m-%dT%H:%M:%SZ')
    
    print("Getting staff list from GitHub organization...")
    staff = auditor.get_all_staff()
    if not staff:
        staff = auditor.get_staff_from_recent_commits(repos, since_iso)
        if staff:
            print(f"Found {len(staff)} staff members from recent commit authors.")
    print(f"Found {len(staff)} staff members.")
    
    evidence_pool = f"【全员清单】: {', '.join(staff)}\n\n"
    
    for i, r in enumerate(repos):
        print(f"[{i+1}/{len(repos)}] Collecting evidence for repository: {r}...")
        evidence_pool += auditor.collect_evidence(r, since_iso)
    
    print("All evidence collected. Calling AI for analysis...")
    full_report = auditor.run_ai_audit(evidence_pool)
    print("AI analysis complete.")
    
    if full_report:
        print("Running style check on generated report...")
        style = utils.classify_text_style(full_report, context="team_audit 日报")
        if isinstance(style, dict):
            if style.get("verdict") == "HUMAN":
                style_note = (
                    "\n### ⚠️ 人类写作高概率标注\n"
                    f"- 判定：{style.get('verdict')}（AI概率: {style.get('likelihood_ai', 0)}）\n"
                    f"- 依据：{style.get('reason', '')}\n"
                )
                print(">> 检测到明显人类风格写作片段，已加入报告重点提示")
            else:
                style_note = (
                    "\n### ✅ 风格提示\n"
                    f"- 判定：{style.get('verdict', 'UNCERTAIN')}（AI概率: {style.get('likelihood_ai', 0)}）\n"
                    f"- 依据：{style.get('reason', '')}\n"
                )
            full_report += style_note
        else:
            print(">> 风格检测返回异常，跳过标注。")

        local_path = auditor.save_to_local(full_report)
        print(f"Report saved to local path: {local_path}")
    else:
        print(">>> ❌ AI did not return a report. Skipping save and send steps.")

if __name__ == "__main__":
    run_audit()
