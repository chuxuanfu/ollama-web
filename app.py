#!/usr/bin/env python3
"""Ollama Web Tools"""

import os, json, subprocess, zipfile, shutil, base64, uuid, hashlib, secrets, time
from datetime import datetime, timedelta
from pathlib import Path
from functools import wraps
from flask import Flask, render_template, request, jsonify, send_file, session, redirect, url_for
from flask_cors import CORS
from werkzeug.utils import secure_filename
import requests
import fitz
from PIL import Image
import io

app = Flask(__name__)
CORS(app)
app.secret_key = secrets.token_hex(32)
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)

AUTH_PASSWORD = "ollama2024"
PASSWORD_HASH = hashlib.sha256(AUTH_PASSWORD.encode()).hexdigest()

UPLOAD_FOLDER = Path(__file__).parent / 'uploads'
OUTPUT_FOLDER = Path(__file__).parent / 'outputs'
GENERATED_IMAGES_FOLDER = Path(__file__).parent / 'generated_images'
ALLOWED_EXTENSIONS = {'txt', 'md', 'pdf', 'doc', 'docx', 'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp'}
OLLAMA_API_BASE = 'http://localhost:11434'

for folder in [UPLOAD_FOLDER, OUTPUT_FOLDER, GENERATED_IMAGES_FOLDER]:
    folder.mkdir(exist_ok=True)

app.config['UPLOAD_FOLDER'] = str(UPLOAD_FOLDER)
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('authenticated'):
            if request.is_json:
                return jsonify({'error': '请先登录', 'redirect': '/login'}), 401
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_ollama_models():
    try:
        response = requests.get(f'{OLLAMA_API_BASE}/api/tags', timeout=10)
        if response.status_code == 200:
            return [m['name'] for m in response.json().get('models', [])]
    except:
        pass
    return []


def categorize_models(models):
    text_models, vision_models, image_models = [], [], []
    for model in models:
        ml = model.lower()
        if any(kw in ml for kw in ['flux', 'stable-diffusion', 'sd', 'sdxl', 'image', 'turbo']):
            image_models.append(model)
        elif any(kw in ml for kw in ['llava', 'vl', 'vision', 'bakllava', 'moondream']):
            vision_models.append(model)
        else:
            text_models.append(model)
    vision_models.sort(key=lambda x: (0 if 'qwen' in x.lower() else 1, x))
    return {'text': text_models, 'vision': vision_models, 'image': image_models, 'all': models}


def ollama_generate(model, prompt, timeout=600):
    try:
        r = requests.post(f'{OLLAMA_API_BASE}/api/generate',
            json={'model': model, 'prompt': prompt, 'stream': False}, timeout=timeout)
        if r.status_code == 200:
            return r.json().get('response', '')
    except Exception as e:
        print(f"[ollama_generate] Error: {e}")
    return None


def ollama_generate_with_image(model, prompt, image_base64, timeout=900):
    """调用 VLM，超时设为15分钟"""
    try:
        print(f"[VLM] Calling {model}...")
        r = requests.post(f'{OLLAMA_API_BASE}/api/generate',
            json={'model': model, 'prompt': prompt, 'images': [image_base64], 'stream': False},
            timeout=timeout)
        print(f"[VLM] Response status: {r.status_code}")
        if r.status_code == 200:
            result = r.json().get('response', '')
            print(f"[VLM] Response length: {len(result)}")
            return result
        else:
            print(f"[VLM] Error response: {r.text[:200]}")
    except requests.exceptions.Timeout:
        print(f"[VLM] Timeout after {timeout}s")
    except Exception as e:
        print(f"[VLM] Error: {e}")
    return None


def extract_text_from_pdf(pdf_path):
    text = ""
    try:
        doc = fitz.open(pdf_path)
        for page in doc:
            page_text = page.get_text()
            if page_text.strip():
                text += page_text + "\n"
        doc.close()
    except Exception as e:
        print(f"PDF error: {e}")
    return text


def extract_text_from_docx(docx_path):
    try:
        from docx import Document
        return '\n'.join([p.text for p in Document(docx_path).paragraphs])
    except:
        return ""


def pdf_pages_to_images(pdf_path):
    """PDF转图片，使用适中的分辨率"""
    images = []
    try:
        doc = fitz.open(pdf_path)
        for page in doc:
            # 2倍缩放，平衡清晰度和处理速度
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
            img_data = pix.tobytes("png")
            images.append(base64.b64encode(img_data).decode('utf-8'))
        doc.close()
    except Exception as e:
        print(f"PDF to image error: {e}")
    return images


def image_to_base64(image_path):
    """图片转base64，如果太大则压缩"""
    try:
        img = Image.open(image_path)
        # 如果图片太大，缩小到合理尺寸
        max_size = 2000
        if img.width > max_size or img.height > max_size:
            ratio = min(max_size / img.width, max_size / img.height)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
            print(f"[Image] Resized to {new_size}")
        
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        return base64.b64encode(buffer.getvalue()).decode('utf-8')
    except Exception as e:
        print(f"Image error: {e}")
        return None


def generate_image_with_ollama(model, prompt, output_path, timeout=300):
    try:
        r = requests.post(f'{OLLAMA_API_BASE}/api/generate',
            json={'model': model, 'prompt': prompt, 'stream': False}, timeout=timeout)
        if r.status_code == 200:
            data = r.json()
            if 'image' in data and data['image']:
                img_data = base64.b64decode(data['image'])
                Image.open(io.BytesIO(img_data)).verify()
                with open(output_path, 'wb') as f:
                    f.write(img_data)
                return True, None
            if 'images' in data and data['images']:
                img_data = base64.b64decode(data['images'][0])
                with open(output_path, 'wb') as f:
                    f.write(img_data)
                return True, None
            return False, "无图片数据"
        return False, f"状态码: {r.status_code}"
    except requests.exceptions.Timeout:
        return False, "超时"
    except Exception as e:
        return False, str(e)


# Routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if hashlib.sha256(request.form.get('password', '').encode()).hexdigest() == PASSWORD_HASH:
            session.permanent = True
            session['authenticated'] = True
            return redirect(url_for('index'))
        return render_template('login.html', error='密码错误')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/')
@login_required
def index():
    return render_template('index.html')


@app.route('/api/models')
@login_required
def get_models():
    return jsonify(categorize_models(get_ollama_models()))


@app.route('/api/translate', methods=['POST'])
@login_required
def translate_and_summarize():
    model = request.form.get('model', 'qwen3:8b')
    text = request.form.get('text', '')
    file = request.files.get('file')
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = UPLOAD_FOLDER / filename
        file.save(filepath)
        ext = filename.rsplit('.', 1)[1].lower()
        if ext == 'pdf':
            text = extract_text_from_pdf(filepath)
        elif ext in ['doc', 'docx']:
            text = extract_text_from_docx(filepath)
        else:
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()
        filepath.unlink()
    
    if not text.strip():
        return jsonify({'error': '没有文本内容'}), 400
    
    cleaned = ollama_generate(model, f"清理以下文本中的无关内容，只保留正文：\n\n{text}") or text
    translation = ollama_generate(model, f"翻译成简体中文，直接输出：\n\n{cleaned}")
    if not translation:
        return jsonify({'error': '翻译失败'}), 500
    summary = ollama_generate(model, f"用简洁的条目列表总结：\n\n{translation}")
    if not summary:
        return jsonify({'error': '总结失败'}), 500
    
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    fn = f'translation_{ts}.md'
    with open(OUTPUT_FOLDER / fn, 'w', encoding='utf-8') as f:
        f.write(f"# 翻译与总结\n\n## 总结\n\n{summary}\n\n## 全文\n\n{translation}\n")
    
    return jsonify({'success': True, 'summary': summary, 'translation': translation, 'filename': fn, 'download_url': f'/api/download/{fn}'})


@app.route('/api/extract-table', methods=['POST'])
@login_required
def extract_table():
    model = request.form.get('model', 'qwen3-vl:32b-instruct')
    file = request.files.get('file')
    
    if not file or not allowed_file(file.filename):
        return jsonify({'error': '请上传有效文件'}), 400
    
    filename = secure_filename(file.filename)
    filepath = UPLOAD_FOLDER / filename
    file.save(filepath)
    
    ext = filename.rsplit('.', 1)[1].lower()
    images_base64 = []
    
    try:
        if ext == 'pdf':
            images_base64 = pdf_pages_to_images(filepath)
        else:
            img_b64 = image_to_base64(filepath)
            if img_b64:
                images_base64 = [img_b64]
    finally:
        filepath.unlink()
    
    if not images_base64:
        return jsonify({'error': '无法处理文件'}), 400
    
    print(f"[Extract] Processing {len(images_base64)} image(s) with {model}")
    
    all_tables = []
    
    prompt = """请精确识别并提取这张图片中的所有文字信息。

要求：
1. 100%准确抄写，不要猜测或编造任何内容
2. 保持表格的原始结构（行数、列数必须一致）
3. 数字、金额、日期等必须完全准确

格式：
- 单独字段用：**字段名**: 值
- 表格用Markdown格式，保持原始列数

请开始提取："""
    
    for i, img_b64 in enumerate(images_base64):
        print(f"[Extract] Processing page {i+1}/{len(images_base64)}...")
        # 15分钟超时
        result = ollama_generate_with_image(model, prompt, img_b64, timeout=900)
        if result and result.strip():
            all_tables.append(f"### 第 {i+1} 页\n\n{result}")
            print(f"[Extract] Page {i+1} done, got {len(result)} chars")
        else:
            print(f"[Extract] Page {i+1} failed or empty")
            all_tables.append(f"### 第 {i+1} 页\n\n*提取失败或超时*")
    
    # 即使部分失败也返回结果
    if not any('提取失败' not in t for t in all_tables):
        return jsonify({'error': '无法提取信息，模型可能超时。建议尝试 llava:latest（速度更快）'}), 500
    
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    fn = f'extraction_{ts}.md'
    with open(OUTPUT_FOLDER / fn, 'w', encoding='utf-8') as f:
        f.write(f"# 文档提取\n\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n模型: {model}\n\n---\n\n{chr(10).join(all_tables)}\n")
    
    return jsonify({'success': True, 'tables': all_tables, 'filename': fn, 'download_url': f'/api/download/{fn}'})


@app.route('/api/generate-images', methods=['POST'])
@login_required
def generate_images():
    model = request.form.get('model', 'x/flux2-klein:9b')
    prompt = request.form.get('prompt', '')
    count = min(max(int(request.form.get('count', 4)), 1), 20)
    
    if not prompt:
        return jsonify({'error': '请输入提示词'}), 400
    
    batch_id = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    batch_folder = GENERATED_IMAGES_FOLDER / batch_id
    batch_folder.mkdir(exist_ok=True)
    
    generated, errors = [], []
    for i in range(count):
        path = batch_folder / f'image_{i+1:03d}.png'
        ok, err = generate_image_with_ollama(model, prompt, path)
        if ok:
            generated.append(str(path))
        else:
            errors.append(f'图片{i+1}: {err}')
        time.sleep(1)
    
    if not generated:
        shutil.rmtree(batch_folder)
        return jsonify({'error': '生成失败', 'details': errors}), 500
    
    zip_fn = f'images_{batch_id}.zip'
    zip_path = OUTPUT_FOLDER / zip_fn
    with zipfile.ZipFile(zip_path, 'w') as zf:
        for f in generated:
            zf.write(f, Path(f).name)
    shutil.rmtree(batch_folder)
    
    return jsonify({'success': True, 'generated_count': len(generated), 'total_requested': count, 'errors': errors, 'filename': zip_fn, 'download_url': f'/api/download/{zip_fn}'})


@app.route('/api/download/<filename>')
@login_required
def download_file(filename):
    fp = OUTPUT_FOLDER / secure_filename(filename)
    return send_file(fp, as_attachment=True) if fp.exists() else (jsonify({'error': '文件不存在'}), 404)


if __name__ == '__main__':
    print(f"\n{'='*50}\n🔐 密码: {AUTH_PASSWORD}\n{'='*50}\n")
    app.run(host='0.0.0.0', port=5051, debug=True)
