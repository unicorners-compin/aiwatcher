#!/bin/bash

set -e

echo -e "\033[36m🚀 Compin AI Tools 一键部署脚本\033[0m"
echo "-----------------------------------------"

# 1. 检查并安装 aichat
if ! command -v aichat &> /dev/null; then
    echo "⬇️  未检测到 aichat，正在下载..."
    mkdir -p ~/.local/bin
    
    # 尝试下载 Linux x86_64 二进制 (v0.25.0)
    # 注意：这里使用 GitHub Release，如果网络不通可能需要换源
    URL="https://github.com/sigoden/aichat/releases/download/v0.25.0/aichat-v0.25.0-x86_64-unknown-linux-musl.tar.gz"
    
    if curl -L -o aichat.tar.gz "$URL"; then
        tar -xzf aichat.tar.gz
        mv aichat-*-linux-musl/aichat ~/.local/bin/aichat
        chmod +x ~/.local/bin/aichat
        rm -rf aichat.tar.gz aichat-*-linux-musl
        echo "✅ aichat 安装成功！"
    else
        echo "❌ 下载失败，请手动安装 aichat 到 ~/.local/bin/"
        exit 1
    fi
else
    echo "✅ aichat 已安装。"
fi

# 2. 配置 aichat
CONFIG_DIR="$HOME/.config/aichat"
CONFIG_FILE="$CONFIG_DIR/config.yaml"
mkdir -p "$CONFIG_DIR"

if [ ! -f "$CONFIG_FILE" ]; then
    echo "⚙️  正在生成 aichat 配置文件..."
    
    read -p "请输入 NewAPI Key (回车使用默认 zyren Key): " INPUT_KEY
    API_KEY=${INPUT_KEY:-"sk-OIERBcF5QnxQqsbgVRsZDsSZjmMnpbPzdwjAfcyYXpXrgxA9"}
    
    cat > "$CONFIG_FILE" <<EOF
model: newapi:gemini-2.5-flash
clients:
  - type: openai-compatible
    name: newapi
    api_base: https://i.compin.net/v1
    api_key: $API_KEY
    models:
      - name: gemini-2.5-flash
EOF
    echo "✅ 配置文件已生成: $CONFIG_FILE"
else
    echo "✅ 配置文件已存在，跳过。"
fi

# 3. 部署 gcp 和 grun
# 假设当前目录下有这两个脚本，或者直接内联写入
# 为了演示方便，这里我们假设脚本内容是内联的，或者从当前目录复制
# 这里我们直接把您刚才生成的最新代码写入目标位置，确保版本一致

TARGET_DIR="$HOME/.local/bin"
mkdir -p "$TARGET_DIR"

echo "📦 正在部署 gcp 和 grun..."

# (写入 gcp 内容 - 为节省篇幅，这里从当前系统复制，或者您需要将 gcp/grun 放在脚本同级目录)
# 这里为了保证独立性，我们假设部署包里包含了 gcp 和 grun
# 在实际使用中，您应该把 deploy_ai_tools.sh, gcp, grun 打包在一起

if [ -f "gcp" ]; then
    cp gcp "$TARGET_DIR/"
    chmod +x "$TARGET_DIR/gcp"
    echo "✅ gcp 部署成功"
else
    echo "⚠️  当前目录下找不到 gcp 文件，跳过部署。"
fi

if [ -f "grun" ]; then
    cp grun "$TARGET_DIR/"
    chmod +x "$TARGET_DIR/grun"
    echo "✅ grun 部署成功"
else
    echo "⚠️  当前目录下找不到 grun 文件，跳过部署。"
fi

# 4. 安装 Python 依赖
echo "🐍 正在检查 Python 依赖..."
if command -v pip3 &> /dev/null; then
    pip3 install --user minio requests configargparse || echo "⚠️  pip 安装部分依赖失败，请手动检查。"
else
    echo "⚠️  未找到 pip3，跳过 Python 依赖安装。"
fi

# 5. 环境变量检查
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    echo "🔧 警告: ~/.local/bin 不在 PATH 中。"
    echo "请运行: echo 'export PATH=\$HOME/.local/bin:\$PATH' >> ~/.bashrc && source ~/.bashrc"
fi

echo "-----------------------------------------"
echo "🎉 部署完成！请尝试运行 'gcp --help' 或 'grun --help'"
