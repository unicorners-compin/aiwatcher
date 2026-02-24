# research_assistant/progress_report_drafter.py
import os
import json
import io
from pathlib import Path
from datetime import datetime, timedelta, timezone
from minio import Minio
import config
from common import utils

class ReportDrafter:
    def __init__(self):
        self.reports_dir = Path("/home/zyren/AIprojectwatch/local_reports")
        self.audit_reports_dir = self.reports_dir
        self.prediction_reports_dir = self.reports_dir / "predictions"
        
    def collect_weekly_data(self):
        """
        Collects all relevant data for the weekly report from various sources.
        """
        # 1. Collect Audit Reports (last 7 days)
        print("Collecting weekly audit reports...")
        audit_data = ""
        for i in range(7):
            target_date = (datetime.now(timezone.utc) - timedelta(days=i)).strftime('%Y-%m-%d')
            file_path = self.audit_reports_dir / f"Audit-Report-{target_date}.md"
            if file_path.exists():
                with open(file_path, "r", encoding="utf-8") as f:
                    audit_data += f"\\n\\n--- Daily Audit Report: {target_date} ---\\n"
                    audit_data += f.read()
        
        # 2. Collect Health Prediction Reports (last week's latest)
        print("Collecting latest health prediction report...")
        prediction_data = ""
        latest_prediction_file = None
        for f in self.prediction_reports_dir.glob('Health-Prediction-*.md'):
            if not latest_prediction_file or f.stat().st_mtime > latest_prediction_file.stat().st_mtime:
                latest_prediction_file = f
        
        if latest_prediction_file:
            with open(latest_prediction_file, "r", encoding="utf-8") as f:
                prediction_data = f.read()

        # 3. TODO: Integrate literature scout and results evaluator summaries if available
        # For now, we'll focus on audit and prediction data.

        return {
            "audit_data": audit_data,
            "prediction_data": prediction_data
        }

    def generate_report_draft(self, collected_data):
        """
        Uses AI to generate a weekly report draft from collected data.
        """
        prompt = f"""
        你是一位经验丰富的项目经理。请根据以下实验室一周的审计报告和项目健康度预测报告，用中文撰写一份专业的项目周报草稿。

        周报应包含以下部分：
        1.  **本周核心进展 (Core Progress this Week)**：总结主要的代码提交、仿真闭环和实验结果。
        2.  **关键数据与洞察 (Key Data & Insights)**：突出重要的审计发现、AI 评估的实验结果亮点或问题。
        3.  **遇到的问题与挑战 (Issues & Challenges Encountered)**：根据审计和预测报告，识别并说明本周遇到的主要技术障碍、驱动问题或团队协作瓶颈。
        4.  **下周计划与风险规避 (Next Week's Plan & Risk Mitigation)**：结合项目健康度预测，提出下周的工作重点和如何规避潜在风险的具体措施。

        请确保报告内容流畅、专业，将零散的数据整合为有逻辑的段落，避免重复。

        --- 一周审计数据 ---
        {collected_data['audit_data']}

        --- 项目健康度预测 ---
        {collected_data['prediction_data']}
        """
        print("Calling AI to draft the weekly report...")
        return utils.call_ai_model(prompt)

def run_progress_report_drafter():
    drafter = ReportDrafter()
    weekly_data = drafter.collect_weekly_data()
    if weekly_data['audit_data'] or weekly_data['prediction_data']:
        report_draft = drafter.generate_report_draft(weekly_data)
        if report_draft:
            # Upload to MinIO
            try:
                endpoint = config.MINIO_ENDPOINT.replace("http://", "").replace("https://", "").rstrip("/")
                client = Minio(
                    endpoint,
                    access_key=config.MINIO_ACCESS_KEY,
                    secret_key=config.MINIO_SECRET_KEY,
                    secure=config.MINIO_SECURE
                )
                filename = f"Draft-Report-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.md"
                data = report_draft.encode('utf-8')
                client.put_object(
                    config.BUCKET_REPORT, 
                    f"drafts/{filename}", 
                    io.BytesIO(data), 
                    len(data), 
                    content_type='text/markdown; charset=utf-8'
                )
                print(f"✅ Draft uploaded to MinIO: {config.BUCKET_REPORT}/drafts/{filename}")
            except Exception as e:
                print(f"❌ Failed to upload draft to MinIO: {e}")

            subject = f"项目周报草稿 ({datetime.now(timezone.utc).strftime('%Y-%m-%d')})"
            if utils.send_markdown_email(subject, report_draft):
                print("✅ Report draft sent successfully.")
            else:
                print("❌ Failed to send report draft.")
        else:
            print("AI failed to generate report draft.")
    else:
        print("Not enough data to draft a weekly report.")

if __name__ == "__main__":
    run_progress_report_drafter()
