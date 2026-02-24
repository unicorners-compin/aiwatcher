import requests
import json
import io
import config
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
        hashes = set()
        try:
            objects = self.minio_client.list_objects(config.BUCKET_SIM, prefix=f"{repo}/", recursive=True)
            for obj in objects:
                if obj.object_name.endswith("meta.json"):
                    data = self.minio_client.get_object(config.BUCKET_SIM, obj.object_name)
                    meta = json.loads(data.read().decode('utf-8'))
                    if "git_commit" in meta:
                        hashes.add(str(meta["git_commit"])[:7])
        except: pass
        return hashes

    def collect_evidence(self, repo):
        """
        综合证据采集：关联代码提交与 MinIO 仿真现场
        """
        # 1. 采集仓库元数据
        readme_url = f"{config.GITEA_URL}/api/v1/repos/{config.GITEA_OWNER}/{repo}/raw/README.md"
        try:
            r = requests.get(readme_url, headers=self.headers, timeout=5)
            repo_readme = r.text[:config.MAX_README_LEN] if r.status_code == 200 else ""
        except: repo_readme = ""

        # 2. 识别项目属性 (SNN/BNN 学术 vs SRv6/DPU 工程)
        academic_keys = ['paper', 'simulation', 'snn', 'bnn', 'thesis', 'model', '仿真', '论文']
        is_academic = any(k in repo.lower() or k in repo_readme.lower() for k in academic_keys)
        
        # 3. 提取仿真 Hash 集合与最新实验快照
        sim_hashes = self._get_all_sim_hashes(repo)
        sim_insight = self._get_latest_sim_insight(repo)
        
        # 4. 构造喂给 AI 的证据池
        evidence = f"### 仓库: {repo} ({'学术仿真型' if is_academic else '系统工程型'})\n"
        evidence += f"**[仓库目标]**: {repo_readme[:200].strip()}...\n"
        evidence += f"**[最新仿真现场洞察]**: {sim_insight}\n" 
        evidence += "--- 本周执行流水 ---\n"

        # 5. 采集 Git Commit 并执行“因果闭环”对账
        since_date = datetime.now(timezone.utc) - timedelta(days=config.AUDIT_DAYS)
        since = since_date.strftime('%Y-%m-%dT%H:%M:%SZ')
        git_api = f"{config.GITEA_URL}/api/v1/repos/{config.GITEA_OWNER}/{repo}/commits?since={since}"
        
        try:
            res = requests.get(git_api, headers=self.headers, timeout=10)
            commits = res.json() if res.status_code == 200 else []
            if not commits:
                evidence += "> 审计提示：本周代码处于维护静默期。\n"
            else:
                for c in commits:
                    sha_short = c['sha'][:7].lower()
                    user = c['commit']['author']['name']
                    msg = c['commit']['message'].strip().split('\n')[0]
                    
                    # 关键对账：检查短 Hash 是否在 MinIO 的 meta.json 索引中
                    matched = sha_short in sim_hashes
                    status = "✅ 仿真已闭环" if matched else ("⚙️ 工程交付" if not is_academic else "❌ 验证滞后")
                    
                    evidence += f"- {user}: {msg} | {status}\n"
        except Exception as e:
            evidence += f"- 数据采集异常: {e}\n"
            
        return evidence + "\n"

    def run_ai_audit(self, all_evidence):
        """生成详细的长篇审计报告"""
        prompt = f"""
        ### 你现在是 Compin 实验室的数字化审计长（Technical Auditor）。
        你不仅是一个监督者，更是一个拥有深厚硬核背景、能够通过数据流看穿科研瓶颈的“高级助教”。

        ### 实验室硬核技术背景：
        - **网络工程**：$SRv6$ 协议栈、DPU 流水线死锁、RDMA 零拷贝、DPDK 内存池分配。
        - **算法理论**：二值神经网络 (BNN) 推理、脉冲神经网络 (SNN) 动力学（含 $\alpha$ 参数优化）、$Riemannian$ 流形几何分析。

        ### ⚠️ 绝对事实认定准则（最高优先级）：
        1. **数据权威性**：如果【本周执行流水】中标记为 `✅ 仿真已闭环`，说明系统已自动对齐 MinIO Hash。你**严禁**在理由中提及“缺乏仿真 Hash”或“验证滞后”。
        2. **现场穿透**：必须深度解读 `[最新仿真现场洞察]`。如果其中提到了具体的指标（如精度、Loss、吞吐量），必须在“理由”中引用这些数据，而非模糊陈述。

        ### 深度审计与建议逻辑：
        1. **学术项目 (Academic)**：
        - 关注 $SNN$ / $BNN$ 的实验说明。若 README 提及“结果一般”或“不收敛”，请结合 $ALPHA$ 参数（点火阈值）或学习率 $0.2$ 等具体参数给出动力学优化建议。
        2. **系统工程 (Engineering)**：
        - 关注 $SRv6$ 与 $DPU$ 的驱动稳定性。若成员正在修改 Runner 或执行逻辑，判断其是否在优化“实验可重复性”。

        ### 穿透性审计要求：
        - **人员拓扑**：跨仓库识别谁是本周的“全能补位”（多仓库闭环），谁是“单点死锁”。
        - **沉默推演**：对于静默成员，必须结合其背景给出至少两个硬核假设（如：正在处理 FPGA 编译死锁、或深陷 $Riemannian$ 测地线公式推导）。
        - **评分梯度**：
            - **9-10分**：有核心代码改动且 `✅ 仿真已闭环`，且实验洞察显示有实质性进展。
            - **7-8分**：工程逻辑完善，或实验正在大规模跑数。
            - **5-6分**：代码频繁改动但实验快照显示“结果一般”或存在 `❌ 验证滞后`。
            - **0-4分**：长期静默或仅有非实质性 README 修改。

        ### 输出格式要求：
        - 语气要**科学、理性、冷峻**，不要哲学废话。
        - 每一项审计结果必须包含【核心建议】
        证据：{all_evidence}
        """
        return self._call_qwen(prompt)

    def condense_for_wps(self, full_report):
        """
        修正逻辑：强制一人一语，切换至温暖鼓励的语气。
        """
        prompt = f"""
        请根据审计报告，为实验室成员撰写一份每日简评。用于手机端推送。
        
        要求：
        1. 严格禁止输出表格。
        2. 必须【一个人对应一句话】：要求极其精炼，包含其核心产出、状态，以及针对性的建议。
        3. 语气要表扬、鼓励、专业且具有科学理性。
        4. 今天的日期是：{datetime.now().strftime('%Y-%m-%d')}。
        5. 格式模板：【成员名】 简评内容。

        报告全文：
        {full_report}
        """
        return self._call_qwen(prompt)

    def _call_qwen(self, prompt):
        payload = {
            "model": config.AI_MODEL_NAME, 
            "messages": [{"role": "user", "content": prompt}], 
            "stream": False,
            "options": {"temperature": config.TEMPERATURE}
        }
        try:
            r = requests.post(config.AI_SERVER_URL, json=payload, timeout=config.REQUEST_TIMEOUT)
            return r.json()['message']['content']
        except Exception as e:
            print(f"❌ AI 服务连接失败: {e}")
            return None

    def save_and_archive(self, report):
        """
        双路存档：本地路径 + MinIO 临时签名链接
        """
        if not report: return None
        date_str = datetime.now().strftime('%Y-%m-%d')
        # 统一文件名格式
        file_name = f"Audit-Report-{date_str}.md"
        
        # 1. 本地物理备份
        local_dir = Path("/home/zyren/AIprojectwatch/local_reports")
        local_dir.mkdir(parents=True, exist_ok=True)
        with open(local_dir / file_name, "w", encoding="utf-8") as f:
            f.write(report)
        print(f">>> 💾 本地备份成功: {local_dir / file_name}")

        # 2. MinIO 上传
        # 修复路径：直接存入 Lab-Audit 文件夹
        minio_key = f"Lab-Audit/{file_name}"
        try:
            data = report.encode('utf-8')
            self.minio_client.put_object(
                config.BUCKET_OBS, 
                minio_key, 
                io.BytesIO(data), 
                len(data), 
                content_type='text/markdown; charset=utf-8'  # 关键点：显式声明字符集
            )
            
            # 3. 核心改进：生成预签名链接 (有效期 7 天)
            # 这样你点击 WPS 里的链接就不会报 AccessDenied 了
            report_url = self.minio_client.presigned_get_object(
                config.BUCKET_OBS, 
                minio_key, 
                expires=timedelta(days=7) 
            )
            print(f">>> 🚀 预签名链接已生成: {report_url}")
            return report_url
            
        except Exception as e:
            print(f">>> ⚠️ MinIO 操作失败: {e}")
            return f"MinIO://{config.BUCKET_OBS}/{minio_key} (签名失败)"
        
    def send_to_wps(self, content, title="🌟 Compin 实验室每日简评", msg_type="text"):
        """
        统一推送至 WPS。
        """
        if not content or len(content.strip()) < 5:
            return False
            
        payload = {"msgtype": msg_type}
    
        if msg_type == "text":
            display_content = f"""{title}
--------------------------
{content.strip()}"""
            payload["text"] = {"content": display_content}
        elif msg_type == "markdown":
            payload["markdown"] = {"text": content.strip()}
        else:
            print(f"❌ [WPS Error]: Unsupported message type: {msg_type}")
            return False
        
        try:
            res = requests.post(
                config.WPS_WEBHOOK_URL, 
                json=payload,
                timeout=15
            )
            return res.json().get("result") == "ok" or res.json().get("errcode") == 0
        except:
            return False
    
    
    def _get_all_sim_hashes(self, repo):
        """
        全量提取仿真索引，支持长 Hash 自动截断对齐
        """
        hashes = set()
        try:
            # 递归搜索仓库目录下所有的 meta.json 文件
            objects = self.minio_client.list_objects(config.BUCKET_SIM, prefix=f"{repo}/", recursive=True)
            for obj in objects:
                if obj.object_name.endswith("meta.json"):
                    data = self.minio_client.get_object(config.BUCKET_SIM, obj.object_name)
                    meta = json.loads(data.read().decode('utf-8'))
                    if "git_commit" in meta:
                        # 核心修正：强制截取前 7 位并转为小写，确保与 Gitea 提交对齐
                        short_sha = str(meta["git_commit"])[:7].lower()
                        hashes.add(short_sha)
        except Exception as e:
            print(f"[-] {repo} Hash 提取异常: {e}")
        return hashes
    
    def _get_latest_sim_insight(self, repo):
        """
        抓取最新的仿真 README 结论，防止 AI 误判“验证滞后”
        """
        try:
            objects = self.minio_client.list_objects(config.BUCKET_SIM, prefix=f"{repo}/", recursive=True)
            # 按修改时间倒序，获取最近一次实验的快照
            sorted_objs = sorted(objects, key=lambda x: x.last_modified, reverse=True)
            
            for obj in sorted_objs:
                # 优先读取文字结论，解决预览乱码只需在上传端保持 UTF-8
                if obj.object_name.endswith("README.md"):
                    data = self.minio_client.get_object(config.BUCKET_SIM, obj.object_name)
                    content = data.read().decode('utf-8')
                    return f"实验快照({obj.last_modified.strftime('%m-%d %H:%M')}): {content[:800]}"
        except: pass
        return "⚠️ 警示：MinIO 中未发现详尽的实验结论文档。"

if __name__ == "__main__":
    auditor = CompinAuditor()
    print(">>> [Compin Auditor] 数字化审计长启动...")
    
    # 自动同步 10-12 人团队成员及组织内的活跃仓库
    repos = auditor.get_active_repos()
    staff = auditor.get_all_staff()
    
    evidence_pool = f"【全员清单】: {', '.join(staff)}\n\n"
    for r in repos:
        print(f"[*] 正在分析仓库流水: {r}")
        # 采集证据，针对 SRv6 或 SNN/BNN 等项目执行双轨审计
        evidence_pool += auditor.collect_evidence(r)
    
    # 步骤 1: 生成详细审计报告
    full_report = auditor.run_ai_audit(evidence_pool)
    
    if full_report:
        # 步骤 2: 执行存档（保留在 Obsidian 目录和本地备份中）
        auditor.save_and_archive(full_report)
        
        # 步骤 3: 这里的改动最为关键——生成纯文本简报并推送
        print(">>> 正在生成纯文本温情简报并推送...")
        # 修改点：不再传入 url，避免 AI 生成无法点击的链接格式
        brief_text = auditor.condense_for_wps(full_report) 
        if auditor.send_to_wps(brief_text, msg_type="markdown"):
            print(f">>> ✅ 简报已通过 WPS 推送 (Markdown 模式)。")