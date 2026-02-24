from fastapi import FastAPI, Request
import uvicorn
import json

app = FastAPI()

@app.post("/api/v1/wps_bot")
async def debug_handle_callback(request: Request):
    # 获取原始二进制数据并转为 JSON
    body = await request.body()
    try:
        data = json.loads(body)
        print("\n" + "="*50)
        print("🔍 捕获到 WPS 原始报文:")
        print(json.dumps(data, indent=4, ensure_ascii=False))
        print("="*50 + "\n")
    except Exception as e:
        print(f"❌ 解析 JSON 失败: {e}")
    
    return {"result": "ok"}

if __name__ == "__main__":
    # 使用与生产环境相同的端口进行测试
    uvicorn.run(app, host="0.0.0.0", port=8555)