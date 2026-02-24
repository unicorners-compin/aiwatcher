#!/usr/bin/env python3
import subprocess
import sys
import os
import argparse
import json

# Add the project root to the Python path using realpath to support symlinks
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), '..'))
sys.path.insert(0, PROJECT_ROOT)

from common import utils
import config

VERSION = "1.1.0"

def load_model_config():
    config_path = os.path.join(PROJECT_ROOT, "models_config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)

def run_command(cmd):
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding='utf-8')
        return result.stdout
    except Exception:
        return ""

def generate_commit_message(diff, user_hint, model_name):
    if not diff.strip():
        return "chore: Metadata update ({})".format(user_hint)
        
    repo_name = os.path.basename(os.getcwd())
    prompt = """你是一位资深的代码工程师，正在为一次代码提交撰写一个符合 Conventional Commits 规范的 Git Commit Message。

**任务指令**:
1. **分析代码变更**: 理解本次提交的核心意图。
2. **遵循规范**: 严格使用 `<type>(<scope>): <subject>` 格式。
3. **提供正文 (Body)**: 在主题行之后，空一行，用更详细的段落解释原因和具体改动。
4. **语言**: 必须使用中文。

**上下文**:
- 用户提示: "{}"
- 仓库名称: "{}"

**Git Diff**:
```diff
{}
```
""".format(user_hint, repo_name, diff[:20000])
    
    print("🧠 Gemini ({}) 正在深度审计代码变更...".format(model_name))
    # Note: utils.call_ai_model currently doesn't take a model_name, 
    # we'll update utils.py next to support this.
    return utils.call_ai_model(prompt)

def main():
    model_cfg = load_model_config()
    
    parser = argparse.ArgumentParser(description="Compin Git Commit Pal - AI Powered Commit Assistant")
    parser.add_argument("hint", nargs="?", default="常规更新", help="Optional hint for the AI about what this commit is about.")
    parser.add_argument("-v", "--version", action="version", version="%(prog)s {}".format(VERSION))
    parser.add_argument("-m", "--model", default=model_cfg["default_model"], help="Specify which AI model to use.")
    
    args = parser.parse_args()

    if not os.getenv('GEMINI_API_KEY'):
        print("❌ 错误: 未发现 GEMINI_API_KEY 环境变量。")
        return

    print("\n>>> [GCP] 正在为 '{}' 准备提交...".format(os.path.basename(os.getcwd())))
    
    run_command("git add .")
    diff = run_command("git diff --cached")
    
    if not diff.strip():
        print("✨ 未发现任何代码变动，操作终止。")
        return

    ai_msg = generate_commit_message(diff, args.hint, args.model)
    if not ai_msg:
        print("❌ AI 生成失败。")
        return
        
    ai_msg = ai_msg.replace('```', '').strip()
    print("\n" + "="*50 + "\n🤖 AI 生成的提交信息:\n\n" + ai_msg + "\n" + "="*50)

    try:
        confirm = input("\n🚀 是否确认提交并推送？(y/n): ")
        if confirm.lower() == 'y':
            commit_cmd = ["git", "commit", "-m", ai_msg]
            if subprocess.run(commit_cmd).returncode == 0:
                print("\n📤 正在推送...")
                subprocess.run(["git", "push"])
                print("\n✅ 任务完成！")
        else:
            print("\n🚫 操作已取消。")
    except KeyboardInterrupt:
        print("\n🚫 操作已中断。")

if __name__ == "__main__":
    main()
