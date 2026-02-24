import requests
import json
import config

def call_qwen(prompt, model=None, temperature=None, stream=False):
    """
    Unified function to call the AI service (Qwen/Ollama).
    """
    model_name = model or config.AI_MODEL_NAME
    temp = temperature if temperature is not None else config.TEMPERATURE
    
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "stream": stream,
        "options": {"temperature": temp}
    }
    
    try:
        response = requests.post(config.AI_SERVER_URL, json=payload, timeout=config.REQUEST_TIMEOUT)
        response.raise_for_status()
        res_json = response.json()
        
        # Handle different response structures if necessary (Ollama standard is 'message' -> 'content')
        if 'message' in res_json:
            return res_json['message']['content']
        elif 'response' in res_json: # Legacy Ollama
            return res_json['response']
        else:
            return str(res_json)
            
    except Exception as e:
        print(f"❌ [AI Error]: {e}")
        return None

def send_to_wps(content, title="Compin 通知", msg_type="text"):
    """
    Unified function to send notifications via WPS Webhook.
    """
    if not content:
        return False
        
    payload = {"msgtype": msg_type}
    
    if msg_type == "text":
        display_content = f"""{title}
--------------------------
{content.strip()}"""
        payload["text"] = {"content": display_content}
    elif msg_type == "markdown":
        payload["markdown"] = {"text": content.strip()}
    else:
        print(f"❌ [WPS Error]: Unsupported message type: {msg_type}")
        return False
    
    try:
        response = requests.post(
            config.WPS_WEBHOOK_URL, 
            json=payload,
            headers={'Content-Type': 'application/json'},
            timeout=15
        )
        res_json = response.json()
        return (res_json.get("result") == "ok") or (res_json.get("errcode") == 0)
    except Exception as e:
        print(f"❌ [WPS Error]: {e}")
        return False
