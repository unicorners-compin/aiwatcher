import json
import asyncio
from fastapi import FastAPI, Request, BackgroundTasks, HTTPException
import uvicorn
import config
from tasks import add_task_to_queue, ai_worker, send_to_wps_official

app = FastAPI()

@app.on_event("startup")
async def startup_event():
    # 启动后台消费者
    asyncio.create_task(ai_worker())

@app.post("/api/v1/wps_bot")
async def handle_wps_callback(request: Request, background_tasks: BackgroundTasks):
    body = await request.body()
    try:
        data = json.loads(body)
    except Exception:
        return {"result": "invalid json"}

    if data.get("robot_key") != config.WPS_ROBOT_ID:
        raise HTTPException(status_code=403, detail="Unauthorized")

    # 1. 唯一一次 ID 提取 (优先使用 creator)
    user_id = data.get("creator") or data.get("sender_id") or "User"
    # 2. 唯一一次 消息 提取
    user_msg = data.get("content", "").replace("@AInotice", "").strip()
    
    # 简单项目识别
    project_label = "普通"
    for tag in ["杂事","行政","会议","报告","截止","提交","评审","实验","数据","应急"]:
        if tag.lower() in user_msg.lower():
            project_label = tag
            break
    
    # 任务入队
    pos = await add_task_to_queue(user_id, user_msg, source='wps', project=project_label)

    # 发送立即响应 (此处不带任何 ID，保证开头清爽)
    background_tasks.add_task(
        send_to_wps_official, 
        f"📩 **任务已受理**\n- 排队位置: [{pos}]\n- 项目分类: {project_label}"
    )
    return {"result": "ok"}

@app.post("/api/v1/chat")
async def internal_chat_api(request: Request):
    """供内部脚本调度"""
    body = await request.body()
    try:
        data = json.loads(body)
    except Exception:
        return {"result": "error"}

    if data.get("token") != config.INTERNAL_API_TOKEN:
        raise HTTPException(status_code=403, detail="Forbidden")

    user_id = data.get("user_id", "internal_script")
    prompt = data.get("prompt", "")
    project = data.get("project", "general")

    # 内部脚本任务入队，source设为 'api'
    # tasks.py 里的 worker 会处理它并最终推送到 WPS
    pos = await add_task_to_queue(user_id, prompt, source='api', project=project)

    return {"result": "accepted", "queue_position": pos}

@app.get("/test_at")
async def test_at():
    from tasks import send_to_wps_official
    test_text = (
        "测试 at 控制\n"
        "<at user_id=\"1655679205\">测试用户</at>"
    )
    await send_to_wps_official(test_text)
    return {"result": "sent"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8555)