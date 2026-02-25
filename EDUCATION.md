# 📚 Ollama Web Tools 技术实现详解

本文档详细介绍了 Ollama Web Tools 三个核心功能的技术实现原理。

---

## 🏗️ 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                        用户设备                              │
│                   (手机/电脑浏览器)                          │
└─────────────────────┬───────────────────────────────────────┘
                      │ HTTP 请求
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                    Flask Web 服务器                          │
│                    (Python 3.12)                            │
│  ┌─────────────┬─────────────┬─────────────┐               │
│  │ /api/       │ /api/       │ /api/       │               │
│  │ translate   │ extract-    │ generate-   │               │
│  │             │ table       │ images      │               │
│  └──────┬──────┴──────┬──────┴──────┬──────┘               │
└─────────┼─────────────┼─────────────┼───────────────────────┘
          │             │             │
          ▼             ▼             ▼
┌─────────────────────────────────────────────────────────────┐
│                    Ollama API 服务                           │
│                 http://localhost:11434                       │
│  ┌─────────────┬─────────────┬─────────────┐               │
│  │ 文本模型    │ 视觉模型    │ 图片生成    │               │
│  │ qwen3       │ llava       │ flux        │               │
│  │ llama3.1    │ qwen3-vl    │ z-image     │               │
│  └─────────────┴─────────────┴─────────────┘               │
└─────────────────────────────────────────────────────────────┘
```

### 技术栈

| 层级 | 技术 | 用途 |
|------|------|------|
| 前端 | HTML5 + CSS3 + JavaScript | 用户界面 |
| 后端 | Python 3.12 + Flask | Web服务器 |
| AI引擎 | Ollama | 本地AI模型推理 |
| 文件处理 | PyMuPDF, python-docx, EasyOCR | 文档解析 |

---

## 📝 Tab 1: 翻译和总结功能

### 功能概述

将用户输入的文本或上传的文件（PDF/TXT/MD/DOCX）进行：
1. 内容清洗（去除广告、格式代码等）
2. 翻译成简体中文
3. 生成内容总结
4. 输出 Markdown 文件

### 实现流程

```
用户输入/上传文件
        │
        ▼
┌───────────────────┐
│  文件类型判断     │
└────────┬──────────┘
         │
    ┌────┴────┬────────┬────────┐
    ▼         ▼        ▼        ▼
  PDF       TXT/MD   DOCX    直接文本
    │         │        │        │
    ▼         ▼        ▼        │
 PyMuPDF   直接读取  python   │
 提取文本           -docx     │
    │         │        │        │
    └────┬────┴────────┴────────┘
         │
         ▼
┌───────────────────┐
│ 步骤1: 清洗文本   │  ← Ollama API (文本模型)
│ 去除无关内容      │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│ 步骤2: 翻译全文   │  ← Ollama API (文本模型)
│ 翻译成简体中文    │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│ 步骤3: 总结内容   │  ← Ollama API (文本模型)
│ 提取要点          │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│ 生成 Markdown     │
│ 文件供下载        │
└───────────────────┘
```

### 核心代码解析

#### 1. 文件上传处理

```python
@app.route('/api/translate', methods=['POST'])
@login_required
def translate_and_summarize():
    model = request.form.get('model', 'qwen3:8b')
    text = request.form.get('text', '')
    file = request.files.get('file')
    
    # 如果上传了文件，提取文本
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)  # 安全处理文件名
        filepath = UPLOAD_FOLDER / filename
        file.save(filepath)
        
        ext = filename.rsplit('.', 1)[1].lower()
        if ext == 'pdf':
            text = extract_text_from_pdf(filepath)  # PDF提取
        elif ext in ['doc', 'docx']:
            text = extract_text_from_docx(filepath)  # Word提取
        elif ext in ['txt', 'md']:
            with open(filepath, 'r', encoding='utf-8') as f:
                text = f.read()  # 直接读取
        
        filepath.unlink()  # 删除临时文件
```

#### 2. PDF文本提取（含OCR）

```python
def extract_text_from_pdf(pdf_path):
    """使用 PyMuPDF 提取PDF文本，扫描件则用OCR"""
    text = ""
    doc = fitz.open(pdf_path)
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        page_text = page.get_text()  # 尝试提取文本层
        
        if page_text.strip():
            # 有文本层，直接使用
            text += page_text + "\n"
        else:
            # 无文本层（扫描件），使用OCR
            pix = page.get_pixmap()  # 页面转图片
            img_data = pix.tobytes("png")
            
            # 保存临时图片
            temp_img_path = f"temp_page_{page_num}.png"
            with open(temp_img_path, 'wb') as f:
                f.write(img_data)
            
            # EasyOCR识别
            import easyocr
            reader = easyocr.Reader(['ch_sim', 'en'])  # 中英文
            result = reader.readtext(temp_img_path)
            ocr_text = ' '.join([item[1] for item in result])
            text += ocr_text + "\n"
    
    doc.close()
    return text
```

#### 3. 调用Ollama进行翻译

```python
def ollama_generate(model, prompt):
    """调用 Ollama API 生成文本"""
    response = requests.post(
        'http://localhost:11434/api/generate',
        json={
            'model': model,      # 例如 'qwen3:8b'
            'prompt': prompt,    # 用户提示词
            'stream': False      # 不使用流式输出
        },
        timeout=600  # 10分钟超时
    )
    
    if response.status_code == 200:
        return response.json().get('response', '')
    return None

# 使用示例 - 翻译
translate_prompt = f"""请将以下文本完整、准确地翻译成简体中文：

{cleaned_text}"""

translation = ollama_generate(model, translate_prompt)
```

#### 4. 生成Markdown输出

```python
# 组装 Markdown 内容
markdown_content = f"""# 文档总结与翻译

生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
使用模型: {model}

---

## 📋 内容总结

{summary}

---

## 📖 翻译全文

{translation}
"""

# 保存文件
output_path = OUTPUT_FOLDER / f'translation_{timestamp}.md'
with open(output_path, 'w', encoding='utf-8') as f:
    f.write(markdown_content)
```

---

## 📊 Tab 2: 表格提取功能

### 功能概述

使用视觉语言模型（VLM）识别上传的 PDF 或图片中的表格/表单信息，提取为 Key-Value 格式的 Markdown 表格。

### 实现流程

```
用户上传 PDF/图片
        │
        ▼
┌───────────────────┐
│  文件类型判断     │
└────────┬──────────┘
         │
    ┌────┴────┐
    ▼         ▼
   PDF       图片
    │         │
    ▼         │
 转换为       │
 图片列表     │
    │         │
    └────┬────┘
         │
         ▼  (每页/每张图片)
┌───────────────────┐
│ 图片转 Base64     │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│ VLM 视觉识别      │  ← Ollama API + 图片
│ (llava/qwen3-vl)  │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│ 输出 Markdown     │
│ 表格格式          │
└───────────────────┘
```

### 核心代码解析

#### 1. PDF转图片

```python
def pdf_pages_to_images(pdf_path):
    """将PDF每页转换为Base64图片"""
    images = []
    doc = fitz.open(pdf_path)
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        # 2倍缩放以提高识别质量
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        img_data = pix.tobytes("png")
        # 转换为Base64
        img_base64 = base64.b64encode(img_data).decode('utf-8')
        images.append(img_base64)
    
    doc.close()
    return images
```

#### 2. 调用VLM识别图片

```python
def ollama_generate_with_image(model, prompt, image_base64):
    """调用 Ollama VLM API，传入图片"""
    response = requests.post(
        'http://localhost:11434/api/generate',
        json={
            'model': model,           # 例如 'llava:latest'
            'prompt': prompt,         # 识别指令
            'images': [image_base64], # Base64图片数组
            'stream': False
        },
        timeout=600
    )
    
    if response.status_code == 200:
        return response.json().get('response', '')
    return None
```

#### 3. 表格提取逻辑

```python
@app.route('/api/extract-table', methods=['POST'])
@login_required
def extract_table():
    model = request.form.get('model', 'llava:latest')
    file = request.files.get('file')
    
    # 获取图片列表
    if ext == 'pdf':
        images_base64 = pdf_pages_to_images(filepath)
    else:
        images_base64 = [image_to_base64(filepath)]
    
    all_tables = []
    
    # 精心设计的提示词
    prompt = """请仔细查看这张图片，提取其中的所有信息。
将信息整理成表格格式，第一列是"项目/字段名"，第二列是"对应的值"。

要求：
1. 提取所有可见的文字信息
2. 以 Markdown 表格格式输出
3. 直接输出表格，不要添加其他解释

输出格式示例：
| 项目 | 值 |
|------|------|
| 姓名 | 张三 |
| 年龄 | 25 |"""
    
    # 处理每一页
    for i, img_b64 in enumerate(images_base64):
        result = ollama_generate_with_image(model, prompt, img_b64)
        if result:
            all_tables.append(f"### 第 {i+1} 页\n\n{result}")
    
    return jsonify({'success': True, 'tables': all_tables, ...})
```

### VLM模型对比

| 模型 | 大小 | 特点 |
|------|------|------|
| llava:latest | 4.7GB | 速度快，通用性好 |
| qwen3-vl:32b | 20GB | 中文识别更准确，速度较慢 |

---

## 🎨 Tab 3: 图片生成功能

### 功能概述

用户输入文字描述（Prompt），调用本地图片生成模型批量生成图片，打包为ZIP下载。

### 实现流程

```
用户输入 Prompt + 数量
        │
        ▼
┌───────────────────┐
│ 创建批次文件夹    │
└────────┬──────────┘
         │
         ▼  (循环N次)
┌───────────────────┐
│ 调用图片生成API   │  ← Ollama API
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│ 解析返回的Base64  │
│ 图片数据          │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│ 保存为 PNG 文件   │
└────────┬──────────┘
         │
         ▼ (循环结束)
┌───────────────────┐
│ 打包为 ZIP 文件   │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│ 返回下载链接      │
└───────────────────┘
```

### 核心代码解析

#### 1. Ollama图片生成API

```python
def generate_image_with_ollama(model, prompt, output_path, timeout_seconds=300):
    """调用 Ollama 图片生成 API"""
    
    response = requests.post(
        'http://localhost:11434/api/generate',
        json={
            'model': model,    # 例如 'x/flux2-klein:9b'
            'prompt': prompt,  # 图片描述
            'stream': False
        },
        timeout=timeout_seconds
    )
    
    if response.status_code == 200:
        data = response.json()
        
        # 重要：Ollama返回的字段是 'image'（单数）
        if 'image' in data and data['image']:
            # Base64解码
            img_data = base64.b64decode(data['image'])
            
            # 验证是有效图片
            from PIL import Image
            import io
            img = Image.open(io.BytesIO(img_data))
            img.verify()
            
            # 保存文件
            with open(output_path, 'wb') as f:
                f.write(img_data)
            
            return True, None
    
    return False, "生成失败"
```

#### 2. 批量生成与打包

```python
@app.route('/api/generate-images', methods=['POST'])
@login_required
def generate_images():
    model = request.form.get('model')
    prompt = request.form.get('prompt')
    count = int(request.form.get('count', 4))
    
    # 创建批次文件夹
    batch_id = datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + str(uuid.uuid4())[:8]
    batch_folder = GENERATED_IMAGES_FOLDER / batch_id
    batch_folder.mkdir(exist_ok=True)
    
    generated_files = []
    errors = []
    
    # 循环生成
    for i in range(count):
        output_path = batch_folder / f'image_{i+1:03d}.png'
        
        success, error_msg = generate_image_with_ollama(model, prompt, output_path)
        
        if success:
            generated_files.append(str(output_path))
        else:
            errors.append(f'图片 {i+1}: {error_msg}')
        
        time.sleep(1)  # 避免过载
    
    # 打包ZIP
    zip_filename = f'generated_images_{batch_id}.zip'
    zip_path = OUTPUT_FOLDER / zip_filename
    
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for file_path in generated_files:
            zipf.write(file_path, Path(file_path).name)
    
    # 清理临时文件
    shutil.rmtree(batch_folder)
    
    return jsonify({
        'success': True,
        'generated_count': len(generated_files),
        'download_url': f'/api/download/{zip_filename}'
    })
```

### 图片生成模型对比

| 模型 | 大小 | 生成时间 | 特点 |
|------|------|----------|------|
| x/flux2-klein:9b | 11GB | ~2分钟/张 | 质量高，细节丰富 |
| x/z-image-turbo | 12GB | ~1.5分钟/张 | 速度较快 |

---

## 🔐 登录认证实现

### Session 认证机制

```python
from functools import wraps
from flask import session, redirect, url_for

# 密码配置（SHA256加密存储）
AUTH_PASSWORD = "ollama2024"
PASSWORD_HASH = hashlib.sha256(AUTH_PASSWORD.encode()).hexdigest()

# 登录装饰器
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('authenticated'):
            # 未登录，重定向到登录页
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# 登录路由
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        password = request.form.get('password')
        # 验证密码
        if hashlib.sha256(password.encode()).hexdigest() == PASSWORD_HASH:
            session['authenticated'] = True
            return redirect(url_for('index'))
        return render_template('login.html', error='密码错误')
    return render_template('login.html')

# 受保护的路由
@app.route('/api/translate', methods=['POST'])
@login_required  # 添加装饰器即可保护
def translate_and_summarize():
    ...
```

---

## 🌐 前后端交互

### 前端 JavaScript 请求示例

```javascript
async function handleTranslate() {
    const model = document.getElementById('translate-model').value;
    const text = document.getElementById('translate-text').value;
    const file = document.getElementById('translate-file').files[0];
    
    // 构建 FormData（支持文件上传）
    const formData = new FormData();
    formData.append('model', model);
    formData.append('text', text);
    if (file) formData.append('file', file);
    
    // 发送POST请求
    const response = await fetch('/api/translate', {
        method: 'POST',
        body: formData  // 不要设置 Content-Type，浏览器会自动处理
    });
    
    const result = await response.json();
    
    if (result.success) {
        // 显示结果
        showResult('translate-result', `
            <div class="success">✅ 处理完成</div>
            <div class="result-box">
                <h4>📋 总结</h4>
                <pre>${result.summary}</pre>
            </div>
            <a href="${result.download_url}" download>📥 下载</a>
        `);
    } else {
        showResult('translate-result', result.error, 'error');
    }
}
```

### API 响应格式

```json
// 成功响应
{
    "success": true,
    "summary": "文章主要讲述了...",
    "translation": "完整翻译内容...",
    "filename": "translation_20260225_123456.md",
    "download_url": "/api/download/translation_20260225_123456.md"
}

// 错误响应
{
    "error": "没有找到可处理的文本内容"
}
```

---

## 📁 项目文件结构

```
ollama-web-tools/
├── app.py                 # Flask主应用（所有后端逻辑）
├── requirements.txt       # Python依赖
├── start.sh              # 启动脚本
├── EDUCATION.md          # 本文档
├── README.md             # 使用说明
│
├── templates/            # Jinja2模板
│   ├── index.html        # 主界面（含3个Tab）
│   └── login.html        # 登录页面
│
├── uploads/              # 临时上传文件（自动清理）
├── outputs/              # 生成的输出文件（供下载）
└── generated_images/     # 临时图片存储（打包后删除）
```

---

## 🔧 关键依赖说明

| 依赖 | 版本 | 用途 |
|------|------|------|
| flask | ≥3.0 | Web框架 |
| flask-cors | ≥4.0 | 跨域支持 |
| requests | ≥2.31 | HTTP客户端（调用Ollama） |
| pymupdf (fitz) | ≥1.23 | PDF处理 |
| python-docx | ≥1.1 | Word文档处理 |
| pillow | ≥10.0 | 图片处理/验证 |
| easyocr | ≥1.7 | OCR文字识别（可选） |

---

## 🚀 运行原理总结

1. **用户访问** → Flask提供静态HTML页面
2. **用户操作** → JavaScript发送AJAX请求到后端API
3. **后端处理** → Python调用Ollama本地API
4. **Ollama推理** → 本地GPU/CPU运行AI模型
5. **返回结果** → JSON响应 + 文件下载链接

整个过程**完全本地运行**，无需联网，数据隐私安全。

---

*文档更新时间: 2026-02-25*
