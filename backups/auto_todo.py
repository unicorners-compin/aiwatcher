import boto3
import requests
import json
import sys
from datetime import datetime
import config 

def get_task_from_ai(content):
    """提取任务逻辑，保持 Qwen 模型的输出"""
    current_date = datetime.now().strftime('%Y-%m-%d')
    prompt = f"请从以下消息中判断事情发展，并从中提取需要特别关注和处理的任务列表，格式为 '- [ ] 任务内容'。参考日期：{current_date}\n内容：\n{content}"
    payload = {
        "model": config.AI_MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0.1}
    }
    try:
        # 10.55.110.89 是西电内网服务器，设置充足的超时
        response = requests.post(config.AI_SERVER_URL, json=payload, timeout=120)
        return response.json()['message']['content'].split("</think>")[-1].strip()
    except Exception as e:
        print(f"❌ [AI Error]: {e}")
        return None

def send_to_wps(task_text, source_file, msg_type="text"):
    """
    发送任务到 WPS。
    修正了对 KDocs Webhook 返回格式 (result: ok) 的判断逻辑。
    """
    current_time = datetime.now().strftime("%H:%M")
    
    payload = {"msgtype": msg_type}
    
    if msg_type == "text":
        display_content = (
            f"🔔 任务自动提醒\n"
            f"来源: {source_file} ({current_time})\n"
            f"--------------------------\n"
            f"{task_text}"
        )
        payload["text"] = {"content": display_content}
    elif msg_type == "markdown":
        markdown_content = (
            f"## 🔔 任务自动提醒\n"
            f"来源: **{source_file}** ({current_time})\n"
            f"---\n"
            f"{task_text}"
        )
        payload["markdown"] = {"text": markdown_content}
    else:
        print(f"❌ [WPS Error]: Unsupported message type: {msg_type}")
        return False
    
    try:
        response = requests.post(
            config.WPS_WEBHOOK_URL, 
            data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            timeout=15
        )
        res_json = response.json()
        
        # 兼容性判断：只要 result 是 ok 或者 errcode 是 0，都算成功
        is_success = (res_json.get("result") == "ok") or (res_json.get("errcode") == 0)
        
        if not is_success:
            print(f"DEBUG: WPS 返回内容异常: {res_json}")
            
        return is_success
    except Exception as e:
        print(f"❌ [WPS Network Error]: {e}")
        return False

def main():
    s3 = boto3.client('s3',
        endpoint_url=config.MINIO_ENDPOINT,
        aws_access_key_id=config.MINIO_ACCESS_KEY,
        aws_secret_access_key=config.MINIO_SECRET_KEY
    )

    try:
        response = s3.list_objects_v2(Bucket=config.BUCKET_OBS, Prefix=config.MINIO_PREFIX)
    except Exception as e:
        print(f"❌ [MinIO 访问失败]: {e}")
        return

    if 'Contents' not in response:
        return

    new_task_entries = []

    for obj in response['Contents']:
        key = obj['Key']
        if key == config.TODO_FILE_KEY or not key.endswith('.md'):
            continue

        # 检查元数据标记，避免重复处理
        meta = s3.head_object(Bucket=config.BUCKET_OBS, Key=key)
        if meta.get('Metadata', {}).get('processed') == 'true':
            continue

        print(f"\n🚀 正在分析: {key}")
        raw_text = s3.get_object(Bucket=config.BUCKET_OBS, Key=key)['Body'].read().decode('utf-8')
        
        tasks = get_task_from_ai(raw_text)
        
        if tasks:
            print(f"[*] AI 提取成功。")
            
            # 无论 WPS 推送结果如何，先加入 todo.md 写入队列，确保数据不丢失
            timestamp_full = datetime.now().strftime("%Y-%m-%d %H:%M")
            new_task_entries.append(f"#### 🚩 来源: {key.split('/')[-1]} ({timestamp_full})\n{tasks}")
            
            # 推送 WPS
            if not send_to_wps(tasks, key.split('/')[-1], msg_type="markdown"):
                print(f"⚠️ WPS 推送失败，详情见上方 DEBUG。")
            else:
                print(f"✅ WPS 推送成功 (Markdown 模式)。")

        # 标记为已处理
        s3.copy_object(
            Bucket=config.BUCKET_OBS, Key=key,
            CopySource={'Bucket': config.BUCKET_OBS, 'Key': key},
            Metadata={'processed': 'true'},
            MetadataDirective='REPLACE'
        )

    # 独立执行 todo.md 回写
    if new_task_entries:
        try:
            try:
                old_data = s3.get_object(Bucket=config.BUCKET_OBS, Key=config.TODO_FILE_KEY)['Body'].read().decode('utf-8')
            except:
                old_data = "# 任务汇总记录\n"
            
            updated = old_data.strip() + "\n\n" + "\n\n".join(new_task_entries) + "\n"
            s3.put_object(Bucket=config.BUCKET_OBS, Key=config.TODO_FILE_KEY, Body=updated.encode('utf-8'))
            print(f"✨ todo.md 更新成功。")
        except Exception as e:
            print(f"❌ [todo.md 写入失败]: {e}")

if __name__ == "__main__":
    main()