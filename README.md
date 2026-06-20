# Chuxuan Fu web
# 🤖 Ollama Web Tools - 本地AI工具箱

一个可以在手机上远程访问的Web应用，使用本地Mac的Ollama AI模型进行处理。

## ✨ 功能特点

### 📝 Tab 1: 翻译和总结
- 输入文本或上传文件（PDF、TXT、MD、DOCX）
- 自动清理广告、格式代码等无关内容
- 完整准确地翻译成简体中文
- 生成简洁的内容总结
- 输出Markdown文件下载

### 📊 Tab 2: 表格提取
- 上传扫描PDF或图片
- 使用视觉语言模型（VLM）识别内容
- 提取关键信息为Key-Value表格
- 输出Markdown格式表格文件

### 🎨 Tab 3: 图片生成
- 输入图片描述prompt
- 自定义生成数量（1-20张）
- 批量调用本地图片生成模型
- 打包为ZIP下载

## 🚀 快速启动

```bash
cd ~/ollama-web-tools
./start.sh
```

或者手动启动：
```bash
cd ~/ollama-web-tools
source venv/bin/activate
python app.py
```

## 📱 访问方式

- **手机访问**: http://192.168.4.22:5050 （需在同一WiFi网络）
- **本地访问**: http://localhost:5050

## 📋 已配置的模型

### 文本处理模型
- qwen3:30b-a3b-instruct-2507-q4_K_M
- qwen3:30b
- qwen3:8b
- llama3.1:8b
- llama3.1:latest

### 视觉语言模型（VLM）
- llava:latest
- qwen3-vl:32b-instruct

### 图片生成模型
- x/flux2-klein:9b
- x/z-image-turbo:latest

## 📁 目录结构

```
ollama-web-tools/
├── app.py              # 主应用程序
├── requirements.txt    # Python依赖
├── start.sh           # 启动脚本
├── templates/
│   └── index.html     # Web界面
├── uploads/           # 临时上传文件
├── outputs/           # 生成的输出文件
└── generated_images/  # 临时图片存储
```

## ⚠️ 注意事项

1. 确保Ollama已安装并运行 (`ollama serve`)
2. 手机和Mac需在同一WiFi网络
3. 大文件处理可能需要较长时间
4. 图片生成功能取决于模型支持

## 🛠️ 停止服务

查找并停止进程：
```bash
pkill -f "python app.py"
```

或查看进程ID后终止：
```bash
lsof -i :5050
kill <PID>
```
