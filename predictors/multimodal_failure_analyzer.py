import paramiko
import config
from common import utils
import io
from minio import Minio
from datetime import datetime

def upload_to_minio(content, filename):
    """上传报告到 MinIO"""
    try:
        endpoint = config.MINIO_ENDPOINT.replace("http://", "").replace("https://", "").rstrip("/")
        client = Minio(
            endpoint,
            access_key=config.MINIO_ACCESS_KEY,
            secret_key=config.MINIO_SECRET_KEY,
            secure=config.MINIO_SECURE
        )
        data = content.encode('utf-8')
        client.put_object(
            config.BUCKET_REPORT, 
            f"health_check/{filename}", 
            io.BytesIO(data), 
            len(data), 
            content_type='text/markdown; charset=utf-8'
        )
        print(f"✅ Report uploaded to MinIO: {config.BUCKET_REPORT}/health_check/{filename}")
    except Exception as e:
        print(f"❌ Failed to upload to MinIO: {e}")

def collect_text_diagnostics(server_config):
    """
    Connects to a server and collects various text-based diagnostic logs.
    Returns a tuple: (is_healthy, diagnostics_data)
    """
    server_ip = server_config['ip']
    diagnostics = {}
    is_healthy = True

    commands = {
        "nvidia-smi": "nvidia-smi",
        "system-status": "uptime && free -m && df -h /",
        "dmesg": "dmesg | grep -iE 'error|fail|warn|nvidia' | tail -n 50"
    }

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        print(f"--- Connecting to {server_ip} to collect diagnostics ---")
        ssh.connect(
            server_config['ip'],
            username=server_config['user'],
            password=server_config['pwd'],
            timeout=10
        )
        
        for name, cmd in commands.items():
            stdin, stdout, stderr = ssh.exec_command(cmd)
            output = stdout.read().decode()
            error = stderr.read().decode()
            full_log = output + error
            diagnostics[name] = full_log

            # Health Check Logic: If nvidia-smi shows 'ERR!' or 'failed', mark as unhealthy
            if name == "nvidia-smi" and ("ERR!" in full_log or "failed" in full_log.lower()):
                print(f"🚨 Health Alert on {server_ip}: nvidia-smi reported errors.")
                is_healthy = False

    except Exception as e:
        print(f"❌ Failed to collect diagnostics from {server_ip}: {e}")
        return (False, {"error": str(e)}) # Mark as unhealthy if connection fails
    finally:
        ssh.close()
    
    return (is_healthy, diagnostics)

def analyze_diagnostics(diagnostics_data, server_ip):
    """
    Sends the collected text diagnostics to the AI model for analysis.
    """
    formatted_data = ""
    for name, log in diagnostics_data.items():
        formatted_data += f"--- {name.upper()} LOG for {server_ip} ---\n{log}\n\n"

    prompt = f"""
    你是一位资深的网站可靠性工程师（SRE）。请分析以下来自服务器 `{server_ip}` 的诊断日志。

    请提供一份详细的中文故障分析报告，包括：
    1.  **根本原因分析 (Root Cause Analysis)**：根据所有日志，最可能的故障根本原因是什么？请结合具体的日志条目进行解释。
    2.  **影响范围评估**：这次故障可能影响了哪些服务？
    3.  **建议的解决方案**：提供一个或多个具体的、可操作的命令行解决方案来修复这个问题。

    诊断日志:
    {formatted_data}
    """
    print(f"🤖 Calling AI for root cause analysis on {server_ip}...")
    return utils.call_ai_model(prompt)

def run_health_check_all():
    """
    Main function to run the health check process for ALL servers in the config.
    """
    for server_config in config.SERVERS:
        is_healthy, diagnostics = collect_text_diagnostics(server_config)
        
        if is_healthy:
            print(f"✅ Server {server_config['ip']} appears to be healthy.")
        else:
            print(f"🩺 Server {server_config['ip']} is unhealthy. Generating detailed analysis...")
            analysis_report = analyze_diagnostics(diagnostics, server_config['ip'])
            if analysis_report:
                print(f"\n--- 🤖 AI Failure Analysis for {server_config['ip']} 🤖 ---")
                print(analysis_report)
                print("-------------------------------------------\n")
                
                # Upload to MinIO
                filename = f"Failure-Analysis-{server_config['ip']}-{datetime.now().strftime('%Y-%m-%d')}.md"
                upload_to_minio(analysis_report, filename)
                
            else:
                print(f"AI analysis failed to generate a report for {server_config['ip']}.")
        print("-" * 50)


if __name__ == "__main__":
    run_health_check_all()
