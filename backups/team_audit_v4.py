import requests
import json
import io
from datetime import datetime, timedelta
from minio import Minio
from pathlib import Path

# === 1. 实验室基础设施配置 ===
CONFIG = {
    "GITEA": {
        "url": "http://localhost:3000",
        "token": "3aa96c88e2e86fd0412e670b19f1080ca5820158",
        "owner": "compin"  # 已修改为你的新组织名
    },
    "BRAIN": {
        "url": "http://10.55.110.89:11434/api/chat",
        "model": "qwen2.5-coder:32b"
        #"model": "deepseek-r1:32b"
    },
    "MINIO": {
        "endpoint": "io.compin.net",
        "access_key": "minioadmin",
        "secret_key": "minioadmin123",
        "sim_bucket": "labsim",
        "obsidian_bucket": "obsidian",
        "secure": True
    }
}

class CompinAuditor:
    def __init__(self):
        self.minio_client = Minio(
            CONFIG["MINIO"]["endpoint"],
            access_key=CONFIG["MINIO"]["access_key"],
            secret_key=CONFIG["MINIO"]["secret_key"],
            secure=CONFIG["MINIO"]["secure"]
        )
        self.headers = {"Authorization": f"token {CONFIG['GITEA']['token']}"}

    def get_all_staff(self):
        """从 Gitea 组织自动获取全员名单"""
        org_name = CONFIG["GITEA"]["owner"]
        url = f'{CONFIG["GITEA"]["url"]}/api/v1/orgs/{org_name}/members'
        try:
            res = requests.get(url, headers=self.headers, timeout=10)
            if res.status_code == 200:
                members = [m['login'] for m in res.json()]
                print(f">>> 成功同步组织成员: {len(members)} 人")
                return members
            else:
                print(f"⚠️ 无法从组织获取名单 (状态码: {res.status_code})")
        except Exception as e:
            print(f"❌ 自动拉取名单失败: {e}")
        return []

    def get_active_repos(self):
        """自动发现组织中所有非空仓库"""
        org_name = CONFIG["GITEA"]["owner"]
        # 修正：改用组织仓库接口
        url = f'{CONFIG["GITEA"]["url"]}/api/v1/orgs/{org_name}/repos'
        res = requests.get(url, headers=self.headers)
        if res.status_code == 200:
            return [r['name'] for r in res.json() if not r['empty']]
        return []

    def get_readme(self, repo):
        readme_url = f"{CONFIG['GITEA']['url']}/api/v1/repos/{CONFIG['GITEA']['owner']}/{repo}/raw/README.md"
        try:
            res = requests.get(readme_url, headers=self.headers, timeout=10)
            if res.status_code == 200:
                return res.text[:2000] 
        except Exception: pass
        return "未找到项目说明文档。"

    def collect_evidence(self, repo):
        readme_content = self.get_readme(repo)
        academic_keywords = ['paper', 'simulation', 'snn', 'bnn', 'thesis', 'model', '仿真', '论文']
        is_academic = any(k in repo.lower() or k in readme_content.lower() for k in academic_keywords)
        
        project_type = "学术仿真型 (Academic)" if is_academic else "系统工程型 (Engineering)"
        audit_standard = "必须对齐 MinIO 仿真 Hash" if is_academic else "重点审计底层逻辑鲁棒性与工程质量"

        evidence = f"### 仓库: {repo}\n"
        evidence += f"**[项目属性]**: {project_type}\n"
        evidence += f"**[审计准则]**: {audit_standard}\n"
        evidence += f"**[项目目标]**:\n{readme_content}\n\n"
        evidence += "--- 本周执行证据 ---\n"

        since = (datetime.utcnow() - timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%SZ')
        git_base_url = f"{CONFIG['GITEA']['url']}/api/v1/repos/{CONFIG['GITEA']['owner']}/{repo}"
        
        try:
            branches_res = requests.get(f"{git_base_url}/branches", headers=self.headers)
            branches = [b['name'] for b in branches_res.json()] if branches_res.status_code == 200 else []
            all_unique_commits = {}
            
            for branch in branches:
                res = requests.get(f"{git_base_url}/commits?since={since}&sha={branch}", headers=self.headers)
                if res.status_code == 200:
                    for c in res.json():
                        sha = c['sha']
                        if sha not in all_unique_commits:
                            all_unique_commits[sha] = {
                                "user": c['commit']['author']['name'],
                                "msg": c['commit']['message'].strip(),
                                "date": c['commit']['author']['date'][:10]
                            }
            
            if not all_unique_commits:
                history_res = requests.get(f"{git_base_url}/commits?limit=2", headers=self.headers)
                history = history_res.json() if history_res.status_code == 200 else []
                evidence += "> **审计提示**：本周所有分支均处于静默状态。\n"
                for c in history:
                    evidence += f"- [最后历史] {c['commit']['author']['name']}: {c['commit']['message'].strip()} ({c['commit']['author']['date'][:10]})\n"
            else:
                sim_hashes = []
                try:
                    objects = self.minio_client.list_objects(CONFIG["MINIO"]["sim_bucket"], prefix=f"{repo}/", recursive=True)
                    for obj in objects:
                        if obj.object_name.endswith("meta.json"):
                            data = self.minio_client.get_object(CONFIG["MINIO"]["sim_bucket"], obj.object_name)
                            meta = json.loads(data.read().decode('utf-8'))
                            if "git_commit" in meta: sim_hashes.append(meta["git_commit"])
                except Exception: pass

                for sha, info in all_unique_commits.items():
                    matched = any(sha.startswith(h) or h.startswith(sha) for h in sim_hashes)
                    if matched: status = "✅ 因果闭环 (匹配成功)"
                    elif not is_academic: status = "⚙️ 工程交付 (无需仿真)"
                    else: status = "❌ 验证滞后 (未发现仿真)"
                    evidence += f"- [更新] **{info['user']}**: {info['msg']} | {status}\n"
        except Exception as e:
            evidence += f"- [系统错误] 数据采集中断: {e}\n"
        return evidence + "\n"

    def run_ai_audit(self, all_evidence):
        """
        基于全量流水、双轨制评价与跨项目人员关联的专家级审计
        """
        prompt = f"""
        ### 你现在是 Compin 实验室的数字化审计长（Technical Auditor）。
        你面对的是一个高度协同的硬核科研团队。你的任务是基于本周【全量项目】的流水证据，自主推演人员与项目的贡献拓扑。

        ### 实验室硬核技术背景：
        - **底层/工程**：SRv6 协议栈、DPU 流水线死锁优化、RDMA 零拷贝、128Bit 计算机指令集、高并发流式计算。
        - **算法/论文**：二值神经网络 (BNN) 推理、脉冲神经网络 (SNN) 动力学、点火逻辑优化、信息几何与 Riemannian 流形分析。

        ### 你的核心审计准则（双轨制）：
        1. **学术仿真型项目 (Academic)**：
           - **核心逻辑**：代码改动必须产生对应的 MinIO 仿真 Hash。
           - **判定**：若【✅ 因果闭环】，分析其算法演进深度；若【❌ 验证滞后】，严厉指出其是否在“水代码”或由于 $ALPHA$ 等动力学参数设置不合理导致实验停滞。
        2. **系统工程型项目 (Engineering)**：
           - **核心逻辑**：追求代码的鲁棒性、底层驱动稳定性、时延优化。
           - **判定**：不强求仿真对账。重点审计其对核心源文件（.c, .h, .cpp）的操作。若解决了 DPU 挂死、RDMA 内存溢出等硬核问题，即便无仿真也应给高分。

        ### 穿透性审计要求：
        - **人员动态关联**：严禁预设分工。通过 `User` 字段跨仓库识别成员足迹。识别谁是本周的“全能补位选手”，谁是“单点死锁选手”。
        - **沉默状态反向推演**：对于本周“全线静默”的成员，必须结合其历史背景（如 DPU 硬件开发或 SNN 理论推导）给出至少三种技术性瓶颈假设（如：硬件时序违例、FPGA 编译死锁、理论公式推导中）。
        - **拒绝平庸评价**：语句要理性、冷峻、科学。直接点名表现卓越和严重滞后的成员，并给出针对性的【导师干预建议】。

        ### 量化榜单格式：
        | 用户名 | 活跃项目/分支（含项目属性） | 技术权重评分 | 角色判定与产出质量 | 核心结论、瓶颈诊断与干预建议 |
        | :--- | :--- | :--- | :--- | :--- |

        ### 评分梯度参照：
        - **9-10分**：硬核分支代码更新 + 完美的仿真因果闭环（学术）或 攻克了底层关键 Bug（工程）。
        - **5-6分**：动作琐碎（仅改文档/注释），或核心代码更新后实验验证严重滞后。
        - **0-2分**：全线静默。触发【强制瓶颈诊断】逻辑。
        
        证据：{all_evidence}
        """
        payload = {"model": CONFIG["BRAIN"]["model"], "messages": [{"role": "user", "content": prompt}], "stream": False}
        try:
            print(f">>> 正在请求 .89 服务器...")
            r = requests.post(CONFIG["BRAIN"]["url"], json=payload, timeout=900)
            message = r.json().get('message', {})
            reasoning, content = message.get('thinking', ""), message.get('content', "")
            if reasoning:
                print("\n🧠 " + "="*20 + " CoT " + "="*20 + "\n" + reasoning + "\n" + "="*50)
            return f"## 审计思维链\n\n{reasoning}\n\n---\n\n{content}" if reasoning else content
        except Exception as e:
            print(f"❌ AI 请求失败: {e}"); return None

    def sync_to_obsidian(self, content):
        if not content: return None
        date_str = datetime.now().strftime('%Y-%m-%d')
        file_name = f"Lab-Audit/Unified-Report-{date_str}.md"
        try:
            data = content.encode('utf-8')
            self.minio_client.put_object(CONFIG["MINIO"]["obsidian_bucket"], file_name, io.BytesIO(data), len(data), content_type='text/markdown')
            return file_name
        except Exception: return None

    def save_local_backup(self, content):
        if not content: return None
        backup_dir = Path("/home/zyren/AIprojectwatch/local_reports")
        backup_dir.mkdir(exist_ok=True)
        file_path = backup_dir / f"Audit-Report-{datetime.now().strftime('%Y-%m-%d')}.md"
        with open(file_path, "w", encoding="utf-8") as f: f.write(content)
        print(f">>> 💾 本地备份: {file_path}")
        return file_path

if __name__ == "__main__":
    auditor = CompinAuditor()
    print(">>> [Compin Auditor] 启动实验室全量自发现审计系统...")
    
    staff_list = auditor.get_all_staff()
    repos = auditor.get_active_repos()
    print(f">>> 发现 {len(repos)} 个活跃项目。")

    full_evidence = "=== 实验室本周全量动态流 (跨项目双轨制视角) ===\n\n"
    full_evidence += f"【实验室核心成员全名单】: {', '.join(staff_list)}\n\n"
    
    for r in repos:
        print(f">>> 采集仓库: {r}")
        full_evidence += auditor.collect_evidence(r)
        full_evidence += "\n" + "="*50 + "\n"
    
    report = auditor.run_ai_audit(full_evidence)
    if report:
        path = auditor.sync_to_obsidian(report)
        auditor.save_local_backup(report)
        print(f">>> 🚀 审计完成: {path}")