# Compin AI 自动化工具链使用教程

**版本**: 1.1.0
**更新日期**: 2026年2月14日

--- 

## 引言

欢迎使用 Compin 实验室 AI 自动化工具链！本工具链旨在通过集成 Google Gemini 的强大能力，大幅提升团队在日常科研和项目管理中的效率。您将学会如何使用 `gcp` (Git Commit Pal) 自动化撰写专业的 Git Commit Message，以及如何使用 `grun` (Gemini Runner / Git Results Uploader) 自动化实验运行、结果分析、报告生成与 MinIO 归档。

这些工具已部署到所有服务器的全局目录 `/usr/local/bin` 中，您在登录后即可直接使用。

## 1. GCP (Git Commit Pal) - 智能提交助手

`gcp` 工具利用 AI 分析您暂存区的代码变更 (`git diff --cached`)，并自动生成符合 Conventional Commits 规范的 Git Commit Message。它能识别代码背后的逻辑意图，帮助您撰写高质量的提交信息。

### 用途
*   自动生成专业、规范的 Git Commit Message。
*   节省撰写提交信息的时间，尤其是在大型或复杂变更时。

### 用法
在您的 Git 仓库目录中，执行 `git add .` 将变更暂存后，直接运行 `gcp`。

```bash
git add .
gcp [您的AI提示词，可选]
```

`[您的AI提示词]` 是可选的，用于为 AI 提供额外上下文，帮助其生成更准确的 Commit Message。

### 命令行参数
*   `--help`: 显示帮助信息。
*   `--version`: 显示 `gcp` 工具的版本。
*   `-m <model_name>`, `--model <model_name>`: 指定用于生成 Commit Message 的 AI 模型。例如 `gcp -m gemini-1.5-pro-latest`。

### 示例

```bash
# 暂存所有变更
git add .

# 让AI自动生成Commit Message
gcp

# 或者提供一个提示词
gcp "修复了MinIO连接中的认证问题，确保了文件上传的稳定性"

# 确认后，gcp 会自动执行 git commit 和 git push
```

AI 生成的 Commit Message 会显示在终端，等待您确认是否提交并推送。

## 2. GRUN (Gemini Runner / Git Results Uploader) - 智能实验归档与分析

`grun` 是您实验室的智能实验助手。它能够根据您的指令运行实验脚本，自动捕获运行日志，调用 AI 分析代码和实验结果，生成专业的 README.md 报告，并将所有实验产出（包括代码、日志、结果文件和 AI 报告）自动归档到 MinIO 存储桶中。

### 用途
*   自动化实验运行和结果捕获。
*   利用 AI 深度分析实验代码和输出，生成可读性高的 README.md 报告。
*   将所有实验相关文件结构化地归档到 MinIO，便于追溯和分享。

### 用法
`grun` 的用法非常灵活，可以适应不同的实验场景：

1.  **仅归档当前 `run_dir` 目录** (例如，您手动运行了实验，想归档结果)
    ```bash
grrun
    ```

2.  **归档指定目录的内容**
    ```bash
grrun <您的结果目录名>
    ```
    例如: `grun my_results_folder` (将会归档 `./my_results_folder/`)

3.  **运行 Python 脚本，然后归档默认 `run_dir` 目录的内容**
    ```bash
grrun <您的实验脚本.py>
    ```
    例如: `grun simulation.py` (将会运行 `simulation.py`，然后归档其在 `./run_dir/` 中产生的输出)

4.  **运行 Python 脚本，然后归档指定目录的内容**
    ```bash
grrun <您的实验脚本.py> <您的结果目录名>
    ```
    例如: `grun training.py output_data` (将会运行 `training.py`，然后归档 `./output_data/`)

### 命令行参数
*   `--help`: 显示帮助信息。
*   `--version`: 显示 `grun` 工具的版本。
*   `-m <model_name>`, `--model <model_name>`: 指定用于实验分析的 AI 模型。例如 `grun training.py -m gemini-1.5-pro-latest`。

### 示例

```bash
# 运行一个实验脚本，并自动分析和归档结果
grrun my_snn_model.py

# 归档一个已经存在的结果目录
grrun existing_experiment_20260214

# 运行一个复杂脚本，并指定自定义的输出目录进行归档
grrun distributed_training.py /mnt/large_storage/run_001
```

## 3. 注意事项

*   **AI API 密钥**：请确保您的 `GEMINI_API_KEY` 环境变量已设置。它已通过部署脚本写入 `/etc/environment`，在您重新登录后会自动生效。
*   **MinIO 访问**：`grun` 需要正确的 MinIO 配置来上传文件。相关配置已在项目 `config.py` 中。
*   **Python 环境**：这些命令的包装脚本已为您处理了 Python 虚拟环境的激活。

--- 

**Compin 实验室 - 自动化科研，赋能未来！**
