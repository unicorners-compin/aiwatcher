import hashlib
import json
import asyncio
import httpx
import time
from email.utils import formatdate
import config

task_queue = asyncio.Queue(maxsize=100)
ai_semaphore = asyncio.Semaphore(1)

async def send_to_wps_official(text_content: str):
    """
    物理级纯净推送：没有任何逻辑去添加 [at:] 或 <at>。
    如果输出里还有标签，那一定是 AI 吐出来的。
    """
    body_dict = {"msgtype": "markdown", "markdown": {"text": text_content}}
    body_bytes = json.dumps(body_dict, separators=(',', ':')).encode('utf-8')
    
    c_md5 = hashlib.md5(body_bytes).hexdigest().lower()
    c_type = "application/json"
    date_gmt = formatdate(timeval=None, localtime=False, usegmt=True)
    secret = config.WPS_SIGN_SECRET.strip()
    string_to_sign = f"{secret}{c_md5}{c_type}{date_gmt}"
    sha1_val = hashlib.sha1(string_to_sign.encode('utf-8')).hexdigest()
    
    headers = {
        "Content-Md5": c_md5, "Content-Type": c_type,
        "DATE": date_gmt, "Authorization": f"{config.WPS_ROBOT_ID}:{sha1_val}"
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        await client.post(config.WPS_WEBHOOK_URL, content=body_bytes, headers=headers)

async def ai_worker():
    """
    行政秘书：强制清除背景干扰。
    """
    print(f"🤖 行政秘书（物理净化版）已启动...")
    
    SYSTEM_INSTRUCTION = (
        "【重要】你现在是一名完全没有背景记忆、没有科研知识的临时行政助手。\n\n"
        "2. 仅处理【输入内容】中明确提到的内容，进行科学化的思考和整理并变成待办事项。\n"
        "3. 格式规范：使用自然段落阐述综述。待办清单必须严格执行 `- [ ] ` 格式。如果存在待办事项则按照日期排序\n\n"

        
    )

    while True:
        context = await task_queue.get()
        user_msg = context['msg']
        project = context.get('project', 'general')
        
        async with ai_semaphore:
            try:
                # 判定是否需要绕过代理 (针对内网域名)
                should_bypass_proxy = "compin.net" in config.AI_SERVER_URL
                
                async with httpx.AsyncClient(
                    proxy=getattr(config, 'GLOBAL_PROXY', None), 
                    trust_env=not should_bypass_proxy, # 如果是内网域名，不使用环境变量代理
                    verify=False, # 允许自签名或内部证书
                    timeout=45.0
                ) as client:
                    # 使用 OpenAI 兼容格式请求 NewAPI (本地网关)
                    payload = {
                        "model": config.AI_MODEL_NAME,
                        "messages": [
                            {"role": "system", "content": SYSTEM_INSTRUCTION},
                            {"role": "user", "content": user_msg}
                        ],
                        "temperature": config.TEMPERATURE
                    }
                    headers = {
                        "Authorization": f"Bearer {config.GEMINI_API_KEY}",
                        "Content-Type": "application/json"
                    }
                    response = await client.post(config.AI_SERVER_URL, json=payload, headers=headers)
                    response.raise_for_status()
                    res_json = response.json()
                    # 解析 OpenAI 格式的响应
                    ai_result = res_json['choices'][0]['message']['content']

                    await asyncio.sleep(1.5)  # 模拟思考时间，增加人情味
                    
                    # 最终推送
                    await send_to_wps_official(f"### ✅ {project} 行政备忘\n{ai_result}")

            except Exception as e:
                print(f"❌ 运行故障: {e}")
            finally:
                task_queue.task_done()

async def add_task_to_queue(user_id: str, user_msg: str, source: str = 'wps', project: str = 'general'):
    current_qsize = task_queue.qsize()
    await task_queue.put({'user_id': user_id, 'msg': user_msg, 'source': source, 'project': project})
    return current_qsize + 1