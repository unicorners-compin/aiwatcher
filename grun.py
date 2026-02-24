import subprocess
import requests
import sys
import os
import json
import socket
import shutil
from datetime import datetime
from pathlib import Path
from minio import Minio

# --- 1. 核心配置 (根据你的实验室环境设定) ---
CONFIG = {
    "LLM_API": "http://10.55.110.89:11434/api/generate",
    "MODEL": "qwen2.5-coder:32b",
    "MINIO": {
        "endpoint": "io.compin.net",
        "access_key": "labsim",
        "secret_key": "FSNWvhS8NdF2aGp",
        "bucket": "labsim",
        "secure": True
    }
}

# --- 2. 基础信息采集工具 ---
def get_git_commit():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL
        ).decode().strip()
    except Exception:
        return None

def get_git_repo_name():
    try:
        repo_full_path = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"], stderr=subprocess.DEVNULL
        ).decode().strip()
        return os.path.basename(repo_full_path)
    except Exception:
        return None

# --- 3. MinIO 上传归档逻辑 ---
def upload_to_minio(run_dir: Path, simulation_name: str):
    m_cfg = CONFIG["MINIO"]
    client = Minio(m_cfg["endpoint"], m_cfg["access_key"], m_cfg["secret_key"], secure=m_cfg["secure"])
    
    if not client.bucket_exists(m_cfg["bucket"]):
        client.make_bucket(m_cfg["bucket"])

    repo_name = get_git_repo_name() or "unsorted"
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_prefix = f"{repo_name}/{ts}"

    all_files = [f.name for f in run_dir.iterdir() if f.is_file() and f.name not in ["meta.json", "index.html"]]
    
    meta = {
        "repo": repo_name,
        "simulation": simulation_name,
        "timestamp": ts,
        "hostname": socket.gethostname(),
        "git_commit": get_git_commit(),
        "files": all_files
    }
    
    with open(run_dir / "meta.json", "w") as f:
        json.dump(meta, f, indent=2)

    index_html = f"<html><body><h1>项目: {repo_name}</h1><h2>任务: {simulation_name}</h2><ul>"
    index_html += "".join([f'<li><a href="{f}">{f}</a></li>' for f in all_files + ["meta.json"]])
    index_html += "</ul></body></html>"
    (run_dir / "index.html").write_text(index_html, encoding='utf-8')

    for f_name in all_files + ["meta.json", "index.html"]:
        client.fput_object(m_cfg["bucket"], f"{run_prefix}/{f_name}", str(run_dir / f_name))

    print(f"\n[OK] 实验归档成功: minio://{m_cfg['bucket']}/{run_prefix}/")

# --- 4. 主执行与 AI 分析逻辑 ---
def start_experiment(script_path):
    target_script = Path(script_path)
    if not target_script.exists():
        print(f"❌ 错误: 找不到脚本 {script_path}")
        return

    run_dir = Path("./run_dir").resolve()
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["EXPERIMENT_RUN_DIR"] = str(run_dir)

    print(f">>> 🚀 正在执行: {target_script.name} ...")
    try:
        result = subprocess.run(
            ["python3", str(target_script)], 
            capture_output=True, 
            text=True, 
            timeout=600, 
            env=env
        )
        run_output = result.stdout if result.returncode == 0 else result.stderr
        status = "成功" if result.returncode == 0 else f"失败(退出码:{result.returncode})"
    except subprocess.TimeoutExpired:
        run_output = "错误: 仿真运行超时(600s)"
        status = "超时"
    except Exception as e:
        run_output = f"运行崩溃: {str(e)}"
        status = "崩溃"

    with open(target_script, "r", encoding="utf-8") as f:
        code_content = f.read()

    # 显式提取元数据
    script_name = target_script.name
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    git_id = get_git_commit() or "N/A"
    host_name = socket.gethostname()

    print(f">>> 🧠 Qwen-Coder 正在生成实验分析报告...")
    # 改进的 Prompt 结构：将元数据与代码/日志分离
    prompt = f"""你是一位严谨的科研专家。请根据以下实验元数据、代码和运行日志生成 README.md 报告。永远使用中文。

        ### 实验元数据
        - 仿真脚本名称: {script_name}
        - 运行日期时间: {current_time}
        - Git 提交 ID: {git_id}
        - 运行主机名: {host_name}

        ### 任务要求
        1. 语气科学理性，采用自然段落阐述，逻辑层级简洁清晰。
        2. 提取关键数值参数并列表，必须包含上述元数据中的脚本名、时间、Git ID 和主机名。
        3. 深入分析代码逻辑，指出算法是否存在明显的 Bug、漏洞或需要改进健壮性的地方。

        ### 源代码
        {code_content}

        ### 运行日志
        {run_output}
        """

    try:
        resp = requests.post(CONFIG["LLM_API"], json={"model": CONFIG["MODEL"], "prompt": prompt, "stream": False})
        ai_report = resp.json().get("response", "AI 总结失败")
        (run_dir / "README.md").write_text(ai_report, encoding='utf-8')
    except Exception as e:
        print(f"⚠️ AI 分析失败: {e}")

    upload_to_minio(run_dir, f"AutoRun_{target_script.stem}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        start_experiment(sys.argv[1])
    else:
        print("用法: python3 runner.py <仿真脚本.py>")
