import hashlib
import time
import json
import httpx
from email.utils import formatdate
import config  # 引用您的 config.py

def get_md5(data_bytes: bytes) -> str:
    """计算 MD5 十六进制表达（小写）"""
    return hashlib.md5(data_bytes).hexdigest().lower()

async def run_wps_official_sign_test():
    # 1. 构造 Body：使用 separators 确保没有多余空格，保证 MD5 的唯一性
    # 修正后的 Body 构造
    body_dict = {
        "msgtype": "markdown",
        "markdown": {
            "text": "### 🛡️ 协议栈完全闭环\n**状态**：签名校验与数据负载均已对齐\n**结论**：链路已就绪，可以开始科研任务自动化。"
        }
    }
    # 必须转换为字节流进行 MD5 计算
    body_bytes = json.dumps(body_dict, separators=(',', ':')).encode('utf-8')
    
    # 2. 计算各个组件
    content_md5 = get_md5(body_bytes)
    content_type = "application/json"
    # 获取标准 GMT 时间字符串
    date_gmt = formatdate(timeval=None, localtime=False, usegmt=True)
    
    # 3. 构造签名字符串 (注意拼接顺序，中间无空格)
    secret = config.WPS_SIGN_SECRET.strip()
    string_to_sign = f"{secret}{content_md5}{content_type}{date_gmt}"
    
    # 4. 执行 SHA1 计算
    sha1_hash = hashlib.sha1(string_to_sign.encode('utf-8')).hexdigest()
    
    # 5. 构造 Authorization 头部 (格式为 key:sha1)
    auth_header = f"{config.WPS_ROBOT_ID}:{sha1_hash}"
    
    # 6. 设置 Header (严格按照官方要求的字段名)
    headers = {
        "Content-Md5": content_md5,
        "Content-Type": content_type,
        "DATE": date_gmt,
        "Authorization": auth_header
    }
    
    print(f"[*] 正在尝试推送消息...")
    print(f"    - DATE: {date_gmt}")
    print(f"    - MD5: {content_md5}")
    print(f"    - Auth: {auth_header[:20]}...")

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            # 关键：使用 content=body_bytes 绕过 httpx 对 Content-Type 的自动修改
            resp = await client.post(
                config.WPS_WEBHOOK_URL, 
                content=body_bytes, 
                headers=headers
            )
            print(f"📥 状态码: {resp.status_code}")
            print(f"📥 响应内容: {resp.text}")
        except Exception as e:
            print(f"❌ 链路异常: {e}")

if __name__ == "__main__":
    import asyncio
    asyncio.run(run_wps_official_sign_test())