import hashlib
import json
import httpx
import asyncio
from fastapi import FastAPI, Request, BackgroundTasks, HTTPException
import uvicorn
from email.utils import formatdate

# 引入既有的配置文件
import config

app = FastAPI(title="Zyren_Lab_Gateway")

# 并发控制：窄带宽环境下（3Mbps）确保控制流稳定
ai_semaphore = asyncio.Semaphore(1)

async def ai_task_analysis_flow(user_content: str, chat_info: dict):
    """
    后台任务：自适应配置并调用 Gemini，最后回传 WPS
    """
    async with ai_semaphore:
        try:
            print(f"[*] AI 队列启动：内容长度 {len(user_content)}")
            
            # 1. 智能 URL 拼接逻辑 (自适应既有 config.py)
            # 如果配置中已包含指令路径，则直接追加 Key；否则进行标准拼接
            if "generateContent" in config.AI_SERVER_URL:
                gemini_url = f"{config.AI_SERVER_URL}?key={config.GEMINI_API_KEY}"
            else:
                base_url = config.AI_SERVER_URL.rstrip('/')
                gemini_url = f"{base_url}/v1beta/models/{config.AI_MODEL_NAME}:generateContent?key={config.GEMINI_API_KEY}"

            # 2. 代理配置兼容性处理 (适配新版 httpx)
            proxy_url = getattr(config, 'GLOBAL_PROXY', None)
            
            # 3. 执行请求
            # 使用 proxy 替换 proxies 以适配 Python 3.14+ 常用环境
            async with httpx.AsyncClient(proxy=proxy_url, timeout=config.REQUEST_TIMEOUT) as client:
                prompt = f"你是一个科研助手，请从以下内容中提取具体的待办任务，以 Markdown 列表输出：\n\n{user_content}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": config.TEMPERATURE}
                }
                
                response = await client.post(gemini_url, json=payload)
                response.raise_for_status() 
                ai_result = response.json()['candidates'][0]['content']['parts'][0]['text']

            # 4. 结果回传至 WPS 机器人
            text_content = f"### 🤖 AI 任务助手\n{ai_result}"
            body_dict = {
                "msgtype": "markdown",
                "markdown": {"text": text_content}
            }
            body_bytes = json.dumps(body_dict, separators=(',', ':')).encode('utf-8')
            
            c_md5 = hashlib.md5(body_bytes).hexdigest().lower()
            c_type = "application/json"
            date_gmt = formatdate(timeval=None, localtime=False, usegmt=True)
            
            secret = config.WPS_SIGN_SECRET.strip()
            string_to_sign = f"{secret}{c_md5}{c_type}{date_gmt}"
            sha1_val = hashlib.sha1(string_to_sign.encode('utf-8')).hexdigest()
            
            headers = {
                "Content-Md5": c_md5,
                "Content-Type": c_type,
                "DATE": date_gmt,
                "Authorization": f"{config.WPS_ROBOT_ID}:{sha1_val}"
            }

            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(config.WPS_WEBHOOK_URL, content=body_bytes, headers=headers)
            print("✅ 任务结果已成功推送至群聊")

        except Exception as e:
            # 提供更科学、理性的错误详情输出
            print(f"❌ 后台 AI 链路故障: {type(e).__name__} - {str(e)}")

@app.post("/api/v1/wps_bot")
async def handle_callback(request: Request, background_tasks: BackgroundTasks):
    """
    接收逻辑：优先信任 Body 校验以规避 Header 被中间件剥离的问题
    """
    body = await request.body()
    try:
        data = json.loads(body)
    except Exception:
        return {"result": "invalid json"}

    # 身份校验逻辑
    if data.get("robot_key") != config.WPS_ROBOT_ID:
        print(f"❌ 身份校验失败")
        raise HTTPException(status_code=403, detail="Robot Key Mismatch")

    # 清理并提取消息
    user_msg = data.get("content", "").replace("@AInotice", "").strip()
    
    # 异步任务分发 (传入 data 字典以补全 chat_info 参数)
    background_tasks.add_task(ai_task_analysis_flow, user_msg, data)
    
    return {"result": "ok"}

@app.get("/api/v1/wps_bot")
async def health_check():
    return {"status": "running", "gateway": "api.compin.net"}

if __name__ == "__main__":
    print(f"🚀 实验室网关已就绪，正在监听 8555 端口...")
    uvicorn.run(app, host="0.0.0.0", port=8555)