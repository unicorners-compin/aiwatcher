import requests
import json
import os
import smtplib
import hashlib
import time
import urllib3
import markdown
from datetime import datetime
from email.utils import formatdate
from email.mime.text import MIMEText
from email.header import Header
import config

# Suppress InsecureRequestWarning
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def call_ai_model(prompt, temperature=None):
    """
    Unified function to call the configured AI model API (NewAPI/OpenAI format).
    """
    api_key = config.GEMINI_API_KEY
    if not api_key:
        print("❌ [AI Error]: GEMINI_API_KEY config not set.")
        return None

    url = config.AI_SERVER_URL
    model_name = config.AI_MODEL_NAME
    temp = temperature if temperature is not None else config.TEMPERATURE
    
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {api_key}'
    }
    
    # OpenAI 兼容 Payload
    payload = {
        "model": model_name,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": temp
    }
    
    # 判定是否需要绕过代理
    should_bypass_proxy = "compin.net" in url
    proxies = {"http": None, "https": None} if should_bypass_proxy else None
    
    try:
        response = requests.post(
            url, 
            headers=headers, 
            json=payload, 
            timeout=config.REQUEST_TIMEOUT,
            proxies=proxies,
            verify=False # 允许内部证书
        )
        response.raise_for_status()
        res_json = response.json()
        
        # OpenAI 兼容 Response 解析
        if 'choices' in res_json and len(res_json['choices']) > 0:
            return res_json['choices'][0]['message']['content']
        
        print(f"❌ [AI Error]: Unexpected API response format: {res_json}")
        return None
            
    except Exception as e:
        print(f"❌ [AI Error]: {e}")
        return None

def send_to_wps(content, title="Compin 通知", msg_type="text"):
    """
    Unified function to send notifications via WPS Webhook with strict SHA1 signing.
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
    
    # 1. Prepare body bytes
    body_bytes = json.dumps(payload, separators=(',', ':')).encode('utf-8')
    
    # 2. Calculate MD5
    c_md5 = hashlib.md5(body_bytes).hexdigest().lower()
    c_type = "application/json"
    date_gmt = formatdate(timeval=None, localtime=False, usegmt=True)
    
    # 3. Calculate SHA1 Signature
    secret = config.WPS_SIGN_SECRET.strip()
    string_to_sign = f"{secret}{c_md5}{c_type}{date_gmt}"
    sha1_val = hashlib.sha1(string_to_sign.encode('utf-8')).hexdigest()
    
    headers = {
        "Content-Md5": c_md5,
        "Content-Type": c_type,
        "DATE": date_gmt,
        "Authorization": f"{config.WPS_ROBOT_ID}:{sha1_val}"
    }
    
    try:
        response = requests.post(
            config.WPS_WEBHOOK_URL, 
            data=body_bytes,
            headers=headers,
            timeout=15
        )
        # Check for 200 OK mostly, but WPS might return 200 with errcode
        if response.status_code != 200:
             print(f"❌ [WPS Error]: HTTP {response.status_code} - {response.text}")
             return False

        res_json = response.json()
        return (res_json.get("result") == "ok") or (res_json.get("errcode") == 0)
    except Exception as e:
        print(f"❌ [WPS Error]: {e}")
        return False

def send_email(subject, html_content):
    """
    Sends an email using the configured Stalwart SMTP server.
    """
    if not html_content:
        return False
        
    sender_email = config.SMTP_SENDER_EMAIL
    receiver_email = config.SMTP_RECIPIENT
    
    message = MIMEText(html_content, 'html', 'utf-8')
    message['From'] = Header(config.SMTP_SENDER_NAME, 'utf-8')
    message['To'] = receiver_email
    message['Subject'] = Header(subject, 'utf-8')
    
    try:
        print(f"Connecting to SMTP server at {config.SMTP_HOST}:{config.SMTP_PORT}...")
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as server:
            server.starttls()  # Enable security
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.sendmail(sender_email, [receiver_email], message.as_string())
        print("✅ Email sent successfully.")
        return True
    except Exception as e:
        print(f"❌ [Email Error]: {e}")
        return False

def send_markdown_email(subject, markdown_content):
    """
    Converts Markdown content to styled HTML and sends it as an email.
    """
    if not markdown_content:
        return False
        
    # Convert Markdown to HTML
    html_body = markdown.markdown(markdown_content, extensions=['tables', 'fenced_code'])
    
    # Add basic styling for email readability
    styled_html = f"""
    <html>
    <head>
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; line-height: 1.6; color: #333; max-width: 800px; margin: 0 auto; padding: 20px; }}
            h1, h2, h3 {{ color: #2c3e50; border-bottom: 1px solid #eaeaea; padding-bottom: 0.3em; }}
            code {{ background-color: #f6f8fa; padding: 0.2em 0.4em; border-radius: 3px; font-family: SFMono-Regular, Consolas, "Liberation Mono", Menlo, monospace; font-size: 85%; }}
            pre {{ background-color: #f6f8fa; padding: 16px; overflow: auto; border-radius: 6px; }}
            blockquote {{ border-left: 4px solid #dfe2e5; color: #6a737d; padding-left: 1em; margin-left: 0; }}
            table {{ border-collapse: collapse; width: 100%; margin-bottom: 1em; }}
            th, td {{ border: 1px solid #dfe2e5; padding: 6px 13px; }}
            th {{ background-color: #f6f8fa; font-weight: 600; }}
            ul, ol {{ padding-left: 2em; }}
            li {{ margin-bottom: 0.25em; }}
            hr {{ height: 0.25em; padding: 0; margin: 24px 0; background-color: #e1e4e8; border: 0; }}
        </style>
    </head>
    <body>
        {html_body}
        <hr>
        <p style="font-size: 0.8em; color: #666; text-align: center;">
            Generated by Compin AI Auditor • {datetime.now().strftime('%Y-%m-%d %H:%M')}
        </p>
    </body>
    </html>
    """
    
    return send_email(subject, styled_html)
