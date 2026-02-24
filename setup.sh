#!/bin/bash

# ==========================================================
# AI Project Watch - 自动化工具链安装脚本
# ==========================================================

GREEN='\033[0;32m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m'

INSTALL_DIR="$HOME/aiprojectwatch"
REPO_URL="http://localhost:3000/compin/AIprojectwatch.git" # Assuming this is your Gitea repo URL

echo -e "${BLUE}>>> 正在为您部署 AI 自动化工具链...${NC}"

# 1. 克隆或更新项目仓库
if [ -d "$INSTALL_DIR" ]; then
    echo "[1/4] 项目目录已存在，正在更新..."
    cd "$INSTALL_DIR"
    git pull
else
    echo "[1/4] 正在从 Gitea 克隆项目到 $INSTALL_DIR..."
    git clone "$REPO_URL" "$INSTALL_DIR"
fi
cd "$INSTALL_DIR"

# 2. 安装/同步 Python 依赖
echo "[2/4] 正在使用 uv 安装项目依赖..."
if command -v uv &> /dev/null; then
    uv pip sync pyproject.toml
else
    echo -e "${RED}错误: 'uv' 命令未找到。请先安装 uv (pip install uv)。${NC}"
    exit 1
fi

# 3. 配置 Gemini API 密钥
ENV_FILE="$INSTALL_DIR/.env"
if grep -q "GEMINI_API_KEY" "$ENV_FILE" 2>/dev/null; then
    echo "[3/4] Gemini API 密钥已存在。"
else
    echo "[3/4] 请输入您的 Gemini API 密钥:"
    read -s -p "API Key: " api_key
    echo "GEMINI_API_KEY=$api_key" > "$ENV_FILE"
    echo -e "\n${GREEN}API 密钥已保存到 .env 文件。${NC}"
fi

# 4. 在 shell 配置文件中设置别名
echo "[4/4] 正在设置 'gcp' 和 'grun' 命令别名..."
SHELL_CONFIG_FILE=""
if [ -n "$BASH_VERSION" ]; then
    SHELL_CONFIG_FILE="$HOME/.bashrc"
elif [ -n "$ZSH_VERSION" ]; then
    SHELL_CONFIG_FILE="$HOME/.zshrc"
else
    echo -e "${RED}警告: 未知 Shell 类型。请手动添加以下别名到您的 shell 配置文件中:${NC}"
    echo "alias gcp='python3 $INSTALL_DIR/tools/gcp.py'"
    echo "alias grun='python3 $INSTALL_DIR/tools/grun.py'"
fi

if [ -n "$SHELL_CONFIG_FILE" ]; then
    # Remove old aliases if they exist
    sed -i "/alias gcp=/d" "$SHELL_CONFIG_FILE"
    sed -i "/alias grun=/d" "$SHELL_CONFIG_FILE"
    
    # Add new aliases
    echo "" >> "$SHELL_CONFIG_FILE"
    echo "# AI Project Watch Tools" >> "$SHELL_CONFIG_FILE"
    echo "alias gcp='python3 $INSTALL_DIR/tools/gcp.py'" >> "$SHELL_CONFIG_FILE"
    echo "alias grun='python3 $INSTALL_DIR/tools/grun.py'" >> "$SHELL_CONFIG_FILE"
fi

echo -e "\n${GREEN}✅ 部署完成！${NC}"
echo -e "请运行以下命令以使新命令生效:"
echo -e "${BLUE}  source $SHELL_CONFIG_FILE${NC}"
