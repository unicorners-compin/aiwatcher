#!/usr/bin/env python3
import subprocess
import sys
import os
import json
import socket
import shutil
import argparse
from datetime import datetime
from pathlib import Path
from minio import Minio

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

def get_git_info(key):
    try:
        return subprocess.check_output(["git"] + key.split(), stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return None

def generate_readme(code_content, run_output, script_name, target_dir, model_name):
    git_id = get_git_info("rev-parse HEAD") or "N/A"
    host_name = socket.gethostname()
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    prompt = """你是一位严谨的科研专家。请根据以下实验元数据、源代码和运行日志，用中文生成一份详细的 README.md 报告。

### 实验元数据
- **仿真脚本**: `{}`
- **运行时间**: `{}`
- **Git 提交 ID**: `{}`
- **运行主机**: `{}`
- **结果目录**: `{}`

### 任务要求
1. **结果总结**: 总结核心发现和关键结果数据。
2. **代码分析**: 深入分析算法逻辑。
3. **问题与建议**: 分析潜在 Bug、性能瓶颈。
4. **格式**: 专业的 Markdown 排版。

### 源代码
```python
{}
```

### 运行日志
```
{}
```
""".format(script_name, current_time, git_id, host_name, target_dir.name, code_content, run_output)

    print("🧠 Gemini ({}) 正在生成实验分析报告...".format(model_name))
    ai_report = utils.call_ai_model(prompt)
    if ai_report:
        (target_dir / "README.md").write_text(ai_report, encoding='utf-8')
        print("✅ AI 报告已生成。")

def archive_to_minio(target_dir: Path, simulation_name: str):
    client = Minio(
        config.MINIO_ENDPOINT.replace("http://", "").replace("https://", ""),
        access_key=config.MINIO_ACCESS_KEY,
        secret_key=config.MINIO_SECRET_KEY,
        secure=config.MINIO_SECURE
    )
    bucket_name = config.BUCKET_SIM
    if not client.bucket_exists(bucket_name):
        client.make_bucket(bucket_name)

    repo_name = os.path.basename(get_git_info("rev-parse --show-toplevel")) or "unsorted"
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_prefix = "{}/{}_{}".format(repo_name, ts, simulation_name)

    files_to_upload = [f for f in target_dir.iterdir() if f.is_file()]
    meta = {
        "repo": repo_name,
        "simulation": simulation_name,
        "timestamp": ts,
        "hostname": socket.gethostname(),
        "git_commit": get_git_info("rev-parse HEAD"),
        "files": [f.name for f in files_to_upload]
    }
    (target_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding='utf-8')
    files_to_upload.append(target_dir / "meta.json")

    for file_path in files_to_upload:
        client.fput_object(bucket_name, "{}/{}".format(run_prefix, file_path.name), str(file_path))
    print("✅ 实验已归档: minio://{}/{}/".format(bucket_name, run_prefix))

def main():
    model_cfg = load_model_config()
    parser = argparse.ArgumentParser(description="Compin Lab Runner - Run scripts and archive results with AI analysis")
    parser.add_argument("script_or_dir", nargs="?", help="Python script to run OR directory to archive.")
    parser.add_argument("target_dir", nargs="?", help="Optional custom target directory for results.")
    parser.add_argument("-v", "--version", action="version", version="%(prog)s {}".format(VERSION))
    parser.add_argument("-m", "--model", default=model_cfg["default_model"], help="AI model for analysis.")

    args = parser.parse_args()
    
    script_to_run = None
    target_dir_str = "run_dir"
    sim_name = "manual_archive"

    if args.script_or_dir:
        if args.script_or_dir.endswith(".py"):
            script_to_run = Path(args.script_or_dir)
            sim_name = script_to_run.stem
            if args.target_dir:
                target_dir_str = args.target_dir
        else:
            target_dir_str = args.script_or_dir
    
    target_dir = Path(target_dir_str).resolve()
    
    if script_to_run:
        print("🚀 正在执行: {} ...".format(script_to_run.name))
        if target_dir.exists(): shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        
        env = os.environ.copy()
        env["EXPERIMENT_RUN_DIR"] = str(target_dir)
        
        try:
            res = subprocess.run(["python3", str(script_to_run)], capture_output=True, text=True, timeout=600, env=env)
            output = res.stdout + res.stderr
            with open(script_to_run, "r", encoding="utf-8") as f:
                code = f.read()
            generate_readme(code, output, script_to_run.name, target_dir, args.model)
        except Exception as e:
            print("❌ 运行失败: {}".format(e))

    if not target_dir.exists() or not any(target_dir.iterdir()):
        print("❌ 错误: 目标目录不存在或为空。")
        return
        
    archive_to_minio(target_dir, sim_name)

if __name__ == "__main__":
    main()
