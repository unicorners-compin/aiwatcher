import requests
import json

# 配置目标网关
GATEWAY_URL = "https://api.compin.net/api/v1/chat"
INTERNAL_TOKEN = "8b19885b4df4ee4287440ecc2b456f4c"

def test_gateway_dispatch():
    # 构造模拟的科研数据分析请求
    payload = {
        "token": INTERNAL_TOKEN,
        "user_id": "SCIserver_Node_01",
        "project": "SporeNet",
        "prompt": "请分析以下 SporeNet 节点的丢包率数据是否存在异常趋势：[0.01, 0.02, 0.05, 0.12, 0.08]"
    }

    try:
        print(f"[*] 正在发起远程调度请求至: {GATEWAY_URL}...")
        response = requests.post(GATEWAY_URL, json=payload, timeout=10)
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ 网关受理成功！")
            print(f"   - 排队位置: {result.get('queue_position')}")
            print(f"   - 项目标签: {result.get('info')}")
        else:
            print(f"❌ 请求失败，状态码: {response.status_code}")
            print(f"   - 错误详情: {response.text}")

    except Exception as e:
        print(f"❌ 网络异常: {e}")

if __name__ == "__main__":
    test_gateway_dispatch()