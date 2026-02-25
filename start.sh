#!/bin/bash

# Ollama Web Tools Startup Script
# Requires Python 3.12

echo "🚀 启动 Ollama Web Tools..."

# Get the directory where the script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# Check Python 3.12
PYTHON_CMD=""
if command -v python3.12 &> /dev/null; then
    PYTHON_CMD="python3.12"
elif command -v /opt/homebrew/bin/python3.12 &> /dev/null; then
    PYTHON_CMD="/opt/homebrew/bin/python3.12"
else
    echo "❌ 错误: 未找到 Python 3.12"
    echo "请安装 Python 3.12: brew install python@3.12"
    exit 1
fi

echo "📌 使用 Python: $PYTHON_CMD"
$PYTHON_CMD --version

# Check if Ollama is running
if ! pgrep -x "ollama" > /dev/null && ! curl -s http://localhost:11434/api/tags > /dev/null 2>&1; then
    echo "⚠️  Ollama未运行，正在启动..."
    ollama serve &
    sleep 3
fi

# Check if venv exists and is using correct Python version
if [ -d "venv" ]; then
    # Check Python version in venv
    VENV_PYTHON_VERSION=$(./venv/bin/python --version 2>&1 | grep -o '3\.[0-9]*')
    if [ "$VENV_PYTHON_VERSION" != "3.12" ]; then
        echo "🔄 虚拟环境Python版本不匹配，重新创建..."
        rm -rf venv
    fi
fi

if [ ! -d "venv" ]; then
    echo "📦 创建Python 3.12虚拟环境..."
    $PYTHON_CMD -m venv venv
fi

# Activate venv and install dependencies
source venv/bin/activate

echo "📦 安装/更新依赖..."
pip install -q --upgrade pip
pip install -q -r requirements.txt

# Get local IP for mobile access
LOCAL_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "localhost")

echo ""
echo "================================================"
echo "✅ Ollama Web Tools 启动成功！"
echo "================================================"
echo ""
echo "🔐 登录密码: ollama2024"
echo ""
echo "📱 手机访问地址: http://${LOCAL_IP}:5051"
echo "💻 本地访问地址: http://localhost:5051"
echo ""
echo "按 Ctrl+C 停止服务"
echo "================================================"
echo ""

# Run the Flask app
python app.py
