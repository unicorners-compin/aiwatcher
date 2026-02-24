import boto3
import requests
import json
import sys
from datetime import datetime
import config 
from common import utils

def get_task_from_ai(content):
    """使用统一工具提取任务"""
    current_date = datetime.now().strftime('%Y-%m-%d')
    prompt = f"请从以下消息中判断事情发展，并从中提取需要特别关注和处理的任务列表，格式为 '- [ ] 任务内容'。参考日期：{current_date}\n内容：\n{content}"
    return utils.call_ai_model(prompt, temperature=0.1)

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

        meta = s3.head_object(Bucket=config.BUCKET_OBS, Key=key)
        if meta.get('Metadata', {}).get('processed') == 'true':
            continue

        print(f"\n🚀 正在分析: {key}")
        raw_text = s3.get_object(Bucket=config.BUCKET_OBS, Key=key)['Body'].read().decode('utf-8')
        
        tasks = get_task_from_ai(raw_text)
        
        if tasks:
            print(f"[*] AI 提取成功。")
            timestamp_full = datetime.now().strftime("%Y-%m-%d %H:%M")
            new_task_entries.append(f"#### 🚩 来源: {key.split('/')[-1]} ({timestamp_full})\n{tasks}")
            
            # 使用统一通知工具
            if not utils.send_to_wps(tasks, title=f"🔔 任务自动提醒 ({key.split('/')[-1]})", msg_type="markdown"):
                print(f"⚠️ WPS 推送失败。")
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
