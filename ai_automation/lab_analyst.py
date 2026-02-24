import os
import requests
import json
import io
from pathlib import Path
from datetime import datetime, timedelta, timezone
import config  # 调用你已有的 config.py
from common import utils
from minio import Minio

class LabAnalyst:
    def __init__(self):
        # 1. 路径定义：必须保留 reports_dir 以便读取每日日报
        self.reports_dir = Path("/home/zyren/AIprojectwatch/local_reports")
        self.local_weekly_dir = self.reports_dir / "weekly"
        self.local_monthly_dir = self.reports_dir / "monthly"
        
        # 确保所有本地子目录存在
        for d in [self.reports_dir, self.local_weekly_dir, self.local_monthly_dir]:
            d.mkdir(parents=True, exist_ok=True)

        # 2. 初始化 MinIO 客户端 (用于同步 Obsidian)
        endpoint = config.MINIO_ENDPOINT.replace("http://", "").replace("https://", "").rstrip("/")
        self.minio_client = Minio(
            endpoint,
            access_key=config.MINIO_ACCESS_KEY,
            secret_key=config.MINIO_SECRET_KEY,
            secure=config.MINIO_SECURE
        )

    def get_aggregated_data(self, days=7):
        """搜集过去 N 天的原始审计报告数据"""
        aggregated_content = ""
        now = datetime.now(timezone.utc)
        found_files = 0
        
        for i in range(days):
            # 这里的日期必须与 team_audit.py 生成的文件名格式严格一致
            target_date = (now - timedelta(days=i)).strftime('%Y-%m-%d')
            file_path = self.reports_dir / f"Audit-Report-{target_date}.md"
            
            if file_path.exists():
                with open(file_path, "r", encoding="utf-8") as f:
                    aggregated_content += f"\n--- 原始数据日期: {target_date} ---\n"
                    aggregated_content += f.read()
                    found_files += 1
        
        return aggregated_content if found_files > 0 else None

    def run_strategic_analysis(self, data, mode="WEEKLY"):
        """调用 Qwen 进行首席科学官 (CSO) 级别的深度分析"""
        role = "首席科学官 (CSO)" if mode == "WEEKLY" else "实验室战略顾问"
        duration = "7 天" if mode == "WEEKLY" else "30 天"
        
        # 提示词强化：侧重于 $SRv6$、$SNN$ 的技术演进分析
        prompt = f"""
        ### 你现在是 Compin 实验室的 {role}。
        你面对的是过去 {duration} 的全量审计流水。请进行【时间演进】与【科研定力】的宏观评估。

         ### 你现在是 Compin 实验室的首席科学官（CSO）。
    你面对的是过去 7 天的每日审计报告。你的任务是跳出单日的琐碎细节，从“时间演进”和“资源博弈”的高度进行宏观评估。

    ### 你的核心分析逻辑：
    1. **工程 vs 学术双轨平衡**：
       - 分析系统工程项目（如 SRv6, RDMA, DPU）是否在稳步积累代码量，避免“周五突击提交”。
       - 分析学术型项目（如 BNN, SNN）是否实现了“改动->仿真->优化”的有效循环。严厉指出那些只有代码修改但连续 7 天无仿真对账的“学术空转”现象。
    2. **进度连续性（Persistence Analysis）**：
       - 识别【有效攻坚】：如某成员连续 3 天针对同一个 DPU 死锁问题进行迭代。
       - 识别【僵尸状态】：哪些成员在名单中，但整整 7 天在所有项目中均无痕迹？请给出针对性的瓶颈假设（硬件故障/理论瓶颈/人员脱节）。
    3. **人力拓扑健康度**：
       - 是否存在“单点崩溃”风险？（例如某个核心项目只有一人在动，且进度停滞）。
       - 识别“全能消防员”：谁在跨多个项目（如同时支援了 CitySaft 和 compin-net）解决技术难题？

    ### 审计输出要求：
    - **宏观态势综述**：使用自然段落，语气冷峻、科学，直接指出实验室本周的整体技术进展是否达到预期。
    - **红黑榜与人力预警**：实名点名。红榜表彰硬核闭环，黑榜预警严重滞后或研究偏离。
    - **趋势化量化表格**：
    | 用户名 | 本周主攻方向 | 核心贡献(含项目性质) | 稳定性/连续性评分 | 潜在风险与下周干预建议 |

        原始审计数据：
        {data}
        """
        
        # 使用统一的AI模型调用函数
        return utils.call_ai_model(prompt)

    def save_report(self, content, mode="WEEKLY"):
        """持久化存储：本地子目录 + MinIO Obsidian 桶"""
        now = datetime.now(timezone.utc)
        
        # 1. 确定文件名和存储路径
        if mode == "WEEKLY":
            year, week, _ = now.isocalendar()
            filename = f"Weekly-Summary-{year}-W{week:02d}.md"
            local_target = self.local_weekly_dir / filename
            minio_key = f"week/{filename}"
        else:
            filename = f"Monthly-Summary-{now.year}-M{now.month:02d}.md"
            local_target = self.local_monthly_dir / filename
            minio_key = f"month/{filename}"

        # 2. 写入本地子目录备份
        with open(local_target, "w", encoding="utf-8") as f:
            f.write(content)
        
        # 3. 推送到 MinIO report 桶
        try:
            data = content.encode('utf-8')
            self.minio_client.put_object(
                config.BUCKET_REPORT, 
                minio_key, 
                io.BytesIO(data), 
                len(data), 
                content_type='text/markdown; charset=utf-8'
            )
            print(f">>> ✅ {mode} 报告归档成功:")
            print(f"    - 本地: {local_target}")
            print(f"    - MinIO: {config.BUCKET_REPORT}/{minio_key}")
        except Exception as e:
            print(f"❌ MinIO 同步失败: {e}")
            
        # 4. 发送邮件通知
        subject = f"🌟 Compin 实验室{mode}战略简报 ({now.strftime('%Y-%m-%d')})"
        if utils.send_markdown_email(subject, content):
             print(f">>> ✅ {mode} 简报已发送至邮箱。")
        else:
             print(f">>> ❌ 邮件发送失败。")

def run_analysis():
    analyst = LabAnalyst()
    today = datetime.now(timezone.utc)
    
    # Weekly analysis logic (e.g., run every Friday)
    # You can add more specific scheduling logic here if needed
    print(">>> 启动周度趋势分析...")
    weekly_data = analyst.get_aggregated_data(days=7)
    if weekly_data:
        report = analyst.run_strategic_analysis(weekly_data, mode="WEEKLY")
        if report:
            analyst.save_report(report, mode="WEEKLY")
    
    # Monthly analysis logic (e.g., run on the 1st of every month)
    if today.day == 1:
        print(">>> 启动月度战略复盘...")
        monthly_data = analyst.get_aggregated_data(days=31)
        if monthly_data:
            m_report = analyst.run_strategic_analysis(monthly_data, mode="MONTHLY")
            if m_report:
                analyst.save_report(m_report, mode="MONTHLY")

if __name__ == "__main__":
    run_analysis()