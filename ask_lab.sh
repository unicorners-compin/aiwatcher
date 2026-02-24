#!/bin/bash

# 检查是否提供了问题
if [ -z "$1" ]; then
  echo "用法: ./ask_lab.sh \"你的问题\""
  echo "例如: ./ask_lab.sh \"最近两周 SNN 项目有哪些关键进展？\""
  exit 1
fi

REPORT_DIR="/home/zyren/AIprojectwatch/local_reports"
SYSTEM_PROMPT="你是 Compin 实验室的档案管理员。以下是实验室的历史审计报告（日报、周报、月报）。请根据这些报告内容，准确回答用户的问题。回答时请引用具体的日期或报告来源。"

echo "🔍 正在读取实验室历史报告..."

# 1. 使用 find 获取所有 .md 文件
# 2. xargs cat 读取所有内容
# 3. 将内容作为上下文，拼接系统提示词和用户问题传递给 aichat
# 注意：aichat 接受 stdin 作为上下文，如果同时提供 prompt 参数，它会将 stdin 视为上下文。

# 方式一：直接拼接所有内容到一个临时的 prompt，利用 stdin
# 但 aichat 的处理方式是：如果有 stdin，则将其作为 user message 的一部分。
# 所以我们可以构造这样的逻辑：
# cat reports... | aichat "System Prompt + User Question"

(
  echo "--- BEGIN CONTEXT ---"
  find "$REPORT_DIR" -name "*.md" -print0 | xargs -0 cat
  echo "--- END CONTEXT ---"
) | ~/.local/bin/aichat --model newapi:gemini-2.5-flash \
  "$SYSTEM_PROMPT

  用户问题: $1"
