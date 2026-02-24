import requests
import json
import io
import os
import yaml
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
        self.headers = {"Authorization": f"token {config.GITEA_TOKEN}"}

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


    def get_all_staff(self):
        url = f'{config.GITEA_URL}/api/v1/orgs/{config.GITEA_OWNER}/members'
        try:
            res = requests.get(url, headers=self.headers, timeout=10)
            return [m['login'] for m in res.json()] if res.status_code == 200 else []
        except: return []

    def get_active_repos(self):
        url = f'{config.GITEA_URL}/api/v1/orgs/{config.GITEA_OWNER}/repos'
        try:
            res = requests.get(url, headers=self.headers, timeout=10)
            return [r['name'] for r in res.json() if not r['empty']] if res.status_code == 200 else []
        except: return []

    def _get_all_sim_hashes(self, repo):
        """
        全量提取仿真索引，仅限 config.BUCKET_SIM
        """
        hashes = set()
        try:
            objects = self.minio_client.list_objects(config.BUCKET_SIM, prefix=f"{repo}/", recursive=True)
            for obj in objects:
                if obj.object_name.endswith("meta.json"):
                    data = self.minio_client.get_object(config.BUCKET_SIM, obj.object_name)
                    meta = json.loads(data.read().decode('utf-8'))
                    if "git_commit" in meta:
                        short_sha = str(meta["git_commit"])[:7].lower()
                        hashes.add(short_sha)
        except Exception as e:
            print(f"[-] {repo} (BUCKET_SIM) Hash 提取异常: {e}")
        return hashes

    def _get_gcp_uploaded_short_hashes(self, repo):
        """
        从 GCP 脚本上传的 MinIO 桶中提取指定仓库下的短哈希。
        新路径结构: {repo}/issues/issue-{id}/{commit_hash}/...
        """
        gcp_hashes = set()
        try:
            # 现在带上前缀进行过滤，实现跨仓库隔离
            prefix = f"{repo}/issues/issue-"
            objects = self.minio_client.list_objects(self.gcp_minio_bucket, prefix=prefix, recursive=True)
            for obj in objects:
                # 对象名称示例: my-repo/issues/issue-123/abc1234/timestamp/file.log
                parts = obj.object_name.split('/')
                # parts[0]=repo, parts[1]=issues, parts[2]=issue-id, parts[3]=hash
                if len(parts) >= 4 and parts[1] == "issues" and parts[2].startswith("issue-"):
                    commit_hash = parts[3] 
                    if len(commit_hash) >= 7: 
                        gcp_hashes.add(commit_hash[:7].lower())
        except Exception as e:
            print(f"[-] GCP MinIO ({self.gcp_minio_bucket}) Hash 提取异常: {e}")
        return gcp_hashes

    def collect_evidence(self, repo):
        """
        综合证据采集：关联代码提交与 MinIO 仿真现场 (labsim) 和 GCP 脚本上传证据 (research-evidence)
        """
        # 1. 提取仿真 Hash 集合 (来自 labsim 桶)
        sim_hashes = self._get_all_sim_hashes(repo)
        
        # 2. 提取 GCP 脚本上传的证据 Hash 集合 (来自 research-evidence 桶)
        # 现在传递 repo 参数以实现精确对账
        gcp_uploaded_hashes = self._get_gcp_uploaded_short_hashes(repo)
        
        # 合并所有证据哈希
        all_evidence_hashes = sim_hashes.union(gcp_uploaded_hashes)

        # 3. 构造喂给 AI 的证据池
        evidence = f"### 仓库: {repo}\n"
        evidence += "--- 今日执行流水 ---\n"

        # 4. 采集 Git Commit 并执行“因果闭环”对账
        since_date = datetime.now(timezone.utc) - timedelta(days=1) # 硬编码为1天，确保是日报
        since = since_date.strftime('%Y-%m-%dT%H:%M:%SZ')
        git_api = f"{config.GITEA_URL}/api/v1/repos/{config.GITEA_OWNER}/{repo}/commits?since={since}"
        
        try:
            res = requests.get(git_api, headers=self.headers, timeout=10)
            commits = res.json() if res.status_code == 200 else []
            if not commits:
                evidence += "> 审计提示：今日代码处于维护静默期。\n"
            else:
                for c in commits:
                    sha_short = c['sha'][:7].lower()
                    user = c['commit']['author']['name']
                    msg = c['commit']['message'].strip().split('\n')[0]
                    
                    # 关键对账：检查短 Hash 是否在合并后的证据哈希集合中
                    matched = sha_short in all_evidence_hashes
                    status = "✅ 证据已闭环" if matched else "❌ 证据缺失/验证滞后"
                    
                    evidence += f"- {user}: {msg} | {status}\n"
        except Exception as e:
            evidence += f"- 数据采集异常: {e}\n"
            
        return evidence + "\n"

    def run_ai_audit(self, all_evidence):
        """生成详细的长篇审计报告"""
        prompt = f"""
        ### 你现在是 Compin 实验室的数字化审计长（Technical Auditor）。
        请根据以下证据，撰写一份详细的中文审计报告。
        
        证据：{all_evidence}
        
        ### 提示词要求：
        1. 详细分析每个仓库的【代码提交】与【MinIO 证据】的对账情况。
        2. 针对证据缺失或验证滞后的情况，提出具体改进建议。
        3. 总结今天的研发进展和关键发现。
        4. 语气专业、客观。
        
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

def run_audit():
    print("Initializing auditor...")
    auditor = CompinAuditor()
    
    print("Getting active repositories from Gitea...")
    repos = auditor.get_active_repos()
    print(f"Found {len(repos)} active repositories.")
    
    print("Getting staff list from Gitea...")
    staff = auditor.get_all_staff()
    print(f"Found {len(staff)} staff members.")
    
    evidence_pool = f"【全员清单】: {', '.join(staff)}\n\n"
    
    for i, r in enumerate(repos):
        print(f"[{i+1}/{len(repos)}] Collecting evidence for repository: {r}...")
        evidence_pool += auditor.collect_evidence(r)
    
    print("All evidence collected. Calling AI for analysis...")
    full_report = auditor.run_ai_audit(evidence_pool)
    print("AI analysis complete.")
    
    if full_report:
        print("Saving report to local disk and MinIO...")
        auditor.save_and_archive(full_report)
        
        print("Report saved. Sending full report to Email...")
        
        if utils.send_markdown_email(f"🌟 Compin 实验室审计报告 - {datetime.now().strftime('%Y-%m-%d')}", full_report):
            print(f">>> ✅ 报告已发送至邮箱。")
        else:
            print(">>> ❌ Failed to send report to Email.")
    else:
        print(">>> ❌ AI did not return a report. Skipping save and send steps.")

if __name__ == "__main__":
    run_audit()
