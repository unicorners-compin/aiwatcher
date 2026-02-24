import os
from pathlib import Path
from datetime import datetime, timedelta
import config
from common import utils

def get_historical_data(days=14):
    """
    Scans the local_reports directory and aggregates the content of audit reports
    from the last N days.
    """
    reports_dir = Path("/home/zyren/AIprojectwatch/local_reports")
    aggregated_content = ""
    found_files = 0
    
    print(f"Scanning for reports from the last {days} days...")
    
    for i in range(days):
        target_date = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
        file_path = reports_dir / f"Audit-Report-{target_date}.md"
        
        if file_path.exists():
            with open(file_path, "r", encoding="utf-8") as f:
                aggregated_content += f"\\n\\n--- Report from: {target_date} ---\\n"
                aggregated_content += f.read()
                found_files += 1
    
    print(f"Found and aggregated {found_files} historical reports.")
    return aggregated_content if found_files > 0 else None

def generate_prediction(data):
    """
    Calls the AI model with a specialized prompt to analyze trends and predict risks.
    """
    prompt = f"""
    你是一位经验丰富的首席技术官（CTO），正在分析一系列的每日工程审计报告。
    你的任务是识别出其中细微的下降趋势，预测未来的风险，并提供可操作的预警，而不仅仅是总结过去。

    请根据以下跨越多天的数据，提供一份“项目健康度预测报告”。请务必使用中文进行分析和回答。

    请分析以下关键领域：
    1.  **项目动力与速度 (Momentum & Velocity)**：是否有项目的提交频率或“因果闭环”验证成功率出现下降？进度是否停滞？
    2.  **新出现的风险 (Emerging Risks)**：是否有团队成员从活跃转为沉寂？某个项目是否变得过度依赖单一个人？
    3.  **危险信号 (Red Flags)**：在特定的项目或个人身上，“验证滞后”或“静默期”的评论是否变得更加频繁？

    请按照以下结构输出你的报告：
    -   **整体健康度总结**：对实验室发展轨迹的简短、高度概括的评估。
    -   **需要关注的项目**：需要特别留意的项目列表。对于每个项目，请解释你识别出的负面趋势，并说明潜在的未来风险。请使用报告中的证据来支持你的观点。
    -   **潜在的人员风险**：列出那些其行为模式表明可能陷入困境、被阻塞或参与度降低的团队成员。

    历史数据：
    {data}
    """
    print("Calling AI for trend analysis and prediction...")
    return utils.call_ai_model(prompt)

def save_prediction_report(content):
    """
    Saves the prediction report to a dedicated directory.
    """
    if not content:
        print("No content to save.")
        return

    output_dir = Path("/home/zyren/AIprojectwatch/local_reports/predictions")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    date_str = datetime.now().strftime('%Y-%m-%d')
    file_path = output_dir / f"Health-Prediction-{date_str}.md"
    
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
        
    print(f"✅ Health prediction report saved to: {file_path}")

def predict_health():
    """Main function to run the health prediction process."""
    historical_data = get_historical_data(days=14)
    if historical_data:
        prediction = generate_prediction(historical_data)
        if prediction:
            save_prediction_report(prediction)
    else:
        print("Not enough historical data to generate a prediction.")

if __name__ == "__main__":
    predict_health()
