import paramiko
import requests
import json
import io
from minio import Minio
from datetime import datetime, timezone
import config 
from common import utils

def get_remote_stats(server):
    """SSH 登录并采集数据"""
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(server['ip'], username=server['user'], password=server['pwd'], timeout=10)
        results = ""
        for key, cmd in config.MONITOR_COMMANDS.items():
            stdin, stdout, stderr = ssh.exec_command(cmd)
            results += f"[{key.upper()}] {server['ip']}:\n{stdout.read().decode().strip()}\n"
        ssh.close()
        return results
    except Exception as e:
        return f"❌ 无法连接到 {server['ip']}: {e}\n"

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
            f"cluster_stats/{filename}", 
            io.BytesIO(data), 
            len(data), 
            content_type='text/markdown; charset=utf-8'
        )
        print(f"✅ Report uploaded to MinIO: {config.BUCKET_REPORT}/cluster_stats/{filename}")
    except Exception as e:
        print(f"❌ Failed to upload to MinIO: {e}")

def main():
    print(f"[*] 开始进行集群巡检 (共 {len(config.SERVERS)} 个节点)...")
    combined_stats = ""
    
    for server in config.SERVERS:
        combined_stats += get_remote_stats(server) + "\n"
    
    print("[*] 正在利用 AI 进行集群诊断...")
    current_date = datetime.now().strftime('%Y-%m-%d')
    prompt = f"""
    你现在是实验室运维助手。请分析以下多台服务器的监控数据，仅提取出需要人工干预的“异常”或“任务”。
    要求：
    1. 必须以 '- [ ] 任务内容' 格式输出。
    2. 如果所有节点正常，请仅返回字符串 'OK'。
    3. 忽略正常的运行数据，只关注驱动失效、磁盘空间不足(>90%)、GPU异常、连接失败等。
    参考日期：{current_date}

    监控数据如下：
    {combined_stats}
    """
    
    tasks = None
    try:
        # 使用统一 AI 工具
        tasks = utils.call_ai_model(prompt, temperature=0.1)
    except Exception as e:
        print(f"❌ AI Analysis Failed: {e}")
        # 如果 AI 失败，生成一个降级报告
        tasks = f"⚠️ AI 分析失败，请人工检查原始数据。\n\n错误信息: {e}\n\n--- 原始监控数据 ---\n{combined_stats}"
        # 强制发送通知
        utils.send_to_wps(tasks, title="🚨 集群巡检异常 (AI失效)", msg_type="markdown")

    if tasks:
        # 保存报告到 MinIO
        filename = f"Cluster-Report-{current_date}.md"
        upload_to_minio(tasks, filename)

        if "OK" not in tasks.upper() and "AI 分析失败" not in tasks:
            # 使用统一通知工具
            utils.send_to_wps(tasks, title="🚀 集群巡检发现异常", msg_type="markdown")
            print("✅ 异常任务已推送到 WPS (Markdown 模式)。")
        elif "AI 分析失败" in tasks:
            print("⚠️ 已发送降级报警。")
        else:
            print("[*] 集群状态良好，无异常任务。")

if __name__ == "__main__":
    main()
