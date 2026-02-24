import subprocess
import requests
import sys
import os
import time
import config

# --- 统一实验室基础设施配置 ---
API_URL = config.AI_SERVER_URL
MODEL = config.AI_MODEL_NAME
API_KEY = config.GEMINI_API_KEY

def run_command(cmd):
    """
    执行 Git 命令并处理 Windows 编码，确保返回字符串
    """
    try:
        # 使用 shell=True 适配 Windows 环境，指定 utf-8 编码
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding='utf-8')
        if result.returncode == 0:
            return result.stdout
        return ""
    except Exception as e:
        print(f"执行 Git 命令失败: {e}")
        return ""

def get_ai_message(diff, user_hint="", repo_name=""):
    if not diff or not diff.strip():
        return f"chore: 提交元数据更新 ({user_hint})"
        
    # 动态构建 Prompt，使其适配任何项目
    prompt = f"""
    你现在是 Compin 实验室的高级代码审计助手。请分析下方的 Git Diff 变动并生成一个极其专业的 Commit Message。
    
    ### 任务指令：
    1. **识别背景**：根据 Diff 中的文件路径、函数名和变动逻辑，自主判定该项目的技术领域（如 AI、网络协议、系统底层、前端等）。
    2. **语义化总结**：严格使用 <type>(<scope>): <subject> 格式。
    3. **技术穿透**：不要只描述表面改动（如“修改了变量”），要描述其背后的逻辑意图（如“优化了内存对齐”、“修正了梯度消失问题”、“调整了协议头部解析偏移”）。
    
    ### 约束：
    - 用户提示（核心参考）：{user_hint}
    - 当前项目：{repo_name}
    - 语言：中文
    
    ### 待分析的 Diff 数据：
    {diff[:20000]}
    """
    payload = {
        "model": MODEL, 
        "messages": [{"role": "user", "content": prompt}]
    }
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    max_retries = 3    # 稍微调低重试，因为 NewAPI 比较稳定
    retry_delay = 3
    
    for attempt in range(max_retries):
        try:
            r = requests.post(API_URL, json=payload, headers=headers, timeout=60)
            
            if r.status_code == 200:
                res_json = r.json()
                return res_json['choices'][0]['message']['content'].strip()
            else:
                print(f"⚠️ 接口异常 (HTTP {r.status_code})，正在重试...")
        
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
            print(f"⏰ 连接超时或被拒绝，可能有多名成员正在并发提交，{retry_delay}s 后重试...")
        
        # 指数退避：每次重试多等几秒，缓解服务器压力
        time.sleep(retry_delay)
        retry_delay += 5 
        
    return f"chore: 自动提交 ({user_hint}) [注: AI 审计服务由于并发过大超时]"

def main():
    print(f"\n>>> [Compin GitLoader] 正在为 {os.path.basename(os.getcwd())} 准备提交...")
    
    # 1. 自动执行 git add .
    run_command("git add .")

    # 2. 获取暂存区变动
    diff = run_command("git diff --cached")
    
    if not diff or not diff.strip():
        print("✨ 未发现任何代码变动，无需操作。")
        return

    # 3. 提取用户输入的提示（若有）
    user_hint = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "常规更新"
    
    print("🧠 Qwen 正在深度审计代码逻辑... (如有并发竞争，请稍候)")
    ai_msg = get_ai_message(diff, user_hint)
    
    # 过滤 AI 可能返回的 Markdown 代码块标签
    ai_msg = ai_msg.replace('```', '').strip()
    
    print(f"\n{'='*40}\nAI 生成的提交信息:\n{ai_msg}\n{'='*40}")

    # 4. 执行提交并推送
    temp_file = ".git/TEMP_COMMIT_MSG"
    try:
        # 显式指定 utf-8 写入临时文件，防止 Windows 下乱码
        with open(temp_file, "w", encoding="utf-8") as f:
            f.write(ai_msg)
        
        confirm = input("\n🚀 是否确认提交并推送远程仓库？(y/n): ")
        if confirm.lower() == 'y':
            # 使用 git commit -F 从文件读取消息
            commit_res = subprocess.run(f"git commit -F {temp_file}", shell=True)
            if commit_res.returncode == 0:
                print("📤 正在推送 (git push) ...")
                subprocess.run("git push", shell=True)
                print("✅ 任务圆满完成！")
            else:
                print("❌ Git Commit 失败，请检查冲突或配置。")
        else:
            print("🚫 操作已取消。")
            
    finally:
        if os.path.exists(temp_file):
            os.remove(temp_file)

if __name__ == "__main__":
    main()