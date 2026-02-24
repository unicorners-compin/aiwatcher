import paramiko
import requests
import json
from datetime import datetime
import config  # 复用已有的服务器列表、AI 及 WPS 配置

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

def ask_ai_for_tasks(all_stats):
    """直接调用 Qwen 分析采集到的原始字符串"""
    current_date = datetime.now().strftime('%Y-%m-%d')
    prompt = f"""
    你现在是实验室运维助手。请分析以下多台服务器的监控数据，仅提取出需要人工干预的“异常”或“任务”。
    要求：
    1. 必须以 '- [ ] 任务内容' 格式输出。
    2. 如果所有节点正常，请仅返回字符串 'OK'。
    3. 忽略正常的运行数据，只关注驱动失效、磁盘空间不足(>90%)、GPU异常、连接失败等。
    参考日期：{current_date}

    监控数据如下：
    {all_stats}
    """
    payload = {
        "model": config.AI_MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0.1}
    }
    try:
        response = requests.post(config.AI_SERVER_URL, json=payload, timeout=120)
        return response.json()['message']['content'].split("</think>")[-1].strip()
    except Exception as e:
        print(f"❌ AI 分析失败: {e}")
        return None

def push_to_wps(tasks, msg_type="text"):

    """

    即时推送消息，不再存档

    """

    if not tasks or "OK" in tasks.upper():

        print("[*] 集群状态良好，无异常任务。")

        return



    payload = {"msgtype": msg_type}



    if msg_type == "text":

        display_content = (

            f"🚀 集群巡检发现异常\n"

            f"巡检时间: {datetime.now().strftime('%H:%M')}\n"

            f"--------------------------\n"

            f"{tasks}\n"

            f"--------------------------\n"

            f"注：本次任务仅通过 WPS 提醒，未进行存档。"

        )

        payload["text"] = {"content": display_content}

    elif msg_type == "markdown":

        markdown_content = (

            f"## 🚀 集群巡检发现异常\n"

            f"巡检时间: {datetime.now().strftime('%H:%M')}\n"

            f"---\n"

            f"{tasks}\n"

            f"---\n"

            f"*注：本次任务仅通过 WPS 提醒，未进行存档。*"

        )

        payload["markdown"] = {"text": markdown_content}

    else:

        print(f"❌ [WPS Error]: Unsupported message type: {msg_type}")

        return False



    try:

        requests.post(config.WPS_WEBHOOK_URL, data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),

                      headers={'Content-Type': 'application/json'}, timeout=15)

        print("✅ 异常任务已即时推送到 WPS")

    except Exception as e:

        print(f"❌ 推送失败: {e}")

def main():
    print(f"[*] 开始进行集群巡检 (共 {len(config.SERVERS)} 个节点)...")
    combined_stats = ""
    
    # 1. 遍历并采集
    for server in config.SERVERS:
        combined_stats += get_remote_stats(server) + "\n"
    
    # 2. 调用 AI 诊断
    print("[*] 正在利用 AI 进行集群诊断...")
    tasks = ask_ai_for_tasks(combined_stats)
    
    # 3. 即时推送
    push_to_wps(tasks, msg_type="markdown")

if __name__ == "__main__":
    main()