from flask import Flask, render_template_string, request, send_from_directory
import requests
from bs4 import BeautifulSoup
import ollama
import re
from markdown import markdown
import os
import json
from datetime import datetime
import glob

app = Flask(__name__)

# Create folders
os.makedirs('pages', exist_ok=True)
DB_FILE = 'database.json'

def load_database():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r', encoding='utf-8') as f:
                return set(json.load(f))
        except:
            return set()
    return set()

def save_to_database(url):
    db = load_database()
    db.add(url)
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(list(db), f)

def is_url_duplicate(url):
    return url in load_database()

def extract_article_title(soup):
    selectors = ['h1', '.article-title h1', '.headline h1', 'h1[data-testid="headline"]']
    for selector in selectors:
        title_elem = soup.select_one(selector)
        if title_elem:
            return title_elem.get_text(strip=True)
    return "Latest News Article"

def generate_news_article(news_url):
    if is_url_duplicate(news_url):
        return None
    
    try:
        print(f"📰 Processing: {news_url}")
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        response = requests.get(news_url, headers=headers, timeout=15)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        real_title = extract_article_title(soup)
        
        for element in soup(['script', 'style', 'nav', 'header', 'footer', 'aside']):
            element.decompose()
        article_text = soup.get_text(separator=' ', strip=True)[:4000]
        
        ollama_response = ollama.chat(model='gpt-oss:20b-cloud', messages=[{
            'role': 'user',
            'content': f'''TITLE: "{real_title}"
CONTENT: "{article_text[:2000]}..."

Rewrite as modern blog post. EXACT FORMAT:
TITLE: [Catchy title]
DATE: {datetime.now().strftime("%m/%d/%Y")}
BODY: ## Intro...'''
        }])
        
        raw_response = ollama_response['message']['content']
        title_match = re.search(r'TITLE:\s*(.+?)(?=\n[A-Z]+:|$)', raw_response, re.DOTALL)
        blog_title = title_match.group(1).strip() if title_match else real_title
        
        date = datetime.now().strftime("%m/%d/%Y")
        body_match = re.search(r'BODY:\s*(.+)', raw_response, re.DOTALL)
        body_markdown = body_match.group(1).strip() if body_match else f"## {blog_title}\n\nContent from {news_url}"
        
        body_html = markdown(body_markdown, extensions=['extra'])
        
        safe_title = re.sub(r'[^\w\s-]', '', blog_title).strip().replace(' ', '-')[:40]
        article_id = len(glob.glob('pages/article-*.html')) + 1
        filename = f'article-{article_id:03d}-{safe_title}.html'
        full_path = os.path.join('pages', filename)
        
        article_html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{blog_title}</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet">
    <style>*{{margin:0;padding:0;box-sizing:border-box;}}body{{font-family:'Inter',sans-serif;max-width:900px;margin:0 auto;background:#0f0f23;color:#e2e8f0;line-height:1.7;}}.blog-header{{background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);padding:80px 40px;text-align:center;}}.blog-title{{font-size:2.8em;font-weight:700;margin-bottom:15px;line-height:1.2;color:white;}}.blog-meta{{color:rgba(255,255,255,0.9);font-size:1.1em;display:flex;justify-content:center;gap:30px;flex-wrap:wrap;}}.article-body{{padding:80px 40px;background:rgba(255,255,255,0.05);backdrop-filter:blur(20px);}}.h1,.h2,.h3{{color:#4ade80;margin:35px 0 20px;}}p{{margin-bottom:25px;font-size:1.15em;}}strong{{color:#60a5fa;}}.back-link{{position:fixed;top:20px;left:20px;background:rgba(0,0,0,0.7);color:white;padding:15px 20px;border-radius:10px;text-decoration:none;font-weight:600;z-index:1000;}}.back-link:hover{{background:rgba(0,0,0,0.9);}}@media(max-width:768px){{.blog-title{{font-size:2.2em;}}.article-body{{padding:40px 20px;}}.back-link{{top:10px;left:10px;padding:12px 16px;font-size:0.9em;}}}}</style>
</head>
<body>
    <a href="/" class="back-link">🏠 Back to Dashboard</a>
    <header class="blog-header">
        <h1 class="blog-title">{blog_title}</h1>
        <div class="blog-meta">
            <span>🗓️ {date}</span>
            <span>✍️ Mohamed Gamal</span>
            <span>🔗 <a href="{news_url}" style="color:#a78bfa;">Original Article</a></span>
        </div>
    </header>
    <article class="article-body">{body_html}</article>
</body>
</html>'''
        
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(article_html)
        save_to_database(news_url)
        print(f"✅ SAVED: pages/{filename}")
        return {'success': True, 'title': blog_title, 'filename': filename}
    except Exception as e:
        print(f"❌ ERROR: {e}")
        return {'success': False, 'error': str(e)}

def get_articles():
    articles = []
    for file in glob.glob('pages/article-*.html'):
        try:
            filename = os.path.basename(file)
            with open(file, 'r', encoding='utf-8') as f:
                content = f.read()
                title_match = re.search(r'<title>([^<]+)</title>', content)
                title = title_match.group(1)[:60] + "..." if title_match else filename
                articles.append({'title': title, 'url': filename})  # filename only
        except:
            continue
    return sorted(articles, key=lambda x: x['url'], reverse=True)

@app.route('/', methods=['GET', 'POST'])
def index():
    message = None
    articles = get_articles()
    total_urls = len(load_database())
    
    if request.method == 'POST':
        url = request.form.get('news_url', '').strip()
        if url:
            result = generate_news_article(url)
            if result and result.get('success'):
                message = f"✅ SUCCESS! Generated: {result['title']}"
                articles = get_articles()  # Refresh list
            else:
                message = f"❌ Error: {result.get('error', 'Failed')}"
    
    # FIXED LINKS - Just filename (Flask serves from pages/)
    articles_html = ''
    for article in articles[:12]:
        articles_html += f'''
        <div class="news-card">
            <h3><a href="/{article['url']}">{article['title']}</a></h3>
            <p>Read full article →</p>
        </div>'''
    
    html_template = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI News Dashboard</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet">
    <style>
        *{{margin:0;padding:0;box-sizing:border-box;}}
        body{{font-family:'Inter',sans-serif;background:linear-gradient(135deg,#0f0f23 0%,#1e1b4b 100%);color:#e2e8f0;min-height:100vh;padding:20px;}}
        .dashboard{{max-width:1300px;margin:0 auto;padding:50px 20px;}}
        .header{{text-align:center;margin-bottom:40px;}}
        .header h1{{font-size:4em;color:transparent;-webkit-background-clip:text;background-clip:text;background:linear-gradient(135deg,#4ade80 0%,#60a5fa 50%,#4ade80 100%);font-weight:800;line-height:1.1;margin-bottom:20px;}}
        .header p{{font-size:1.4em;color:#94a3b8;}}

        .url-input-section{{background:rgba(255,255,255,0.08);backdrop-filter:blur(25px);padding:40px;border-radius:25px;margin-bottom:50px;border:1px solid rgba(255,255,255,0.2);text-align:center;}}
        .url-input-section h2{{color:#4ade80;margin-bottom:25px;font-size:2em;}}
        .url-form{{max-width:700px;margin:0 auto;display:flex;gap:15px;flex-wrap:wrap;justify-content:center;}}
        .url-form input{{flex:1;min-width:400px;padding:20px 25px;font-size:1.1em;border:none;border-radius:15px;background:rgba(255,255,255,0.15);color:#e2e8f0;box-shadow:0 5px 15px rgba(0,0,0,0.2);}}
        .url-form button{{padding:20px 40px;font-size:1.1em;font-weight:600;background:linear-gradient(135deg,#4ade80,#22c55e);color:white;border:none;border-radius:15px;cursor:pointer;transition:all 0.3s;box-shadow:0 10px 25px rgba(74,222,128,0.3);}}
        .url-form button:hover{{transform:translateY(-3px);box-shadow:0 15px 40px rgba(74,222,128,0.5);}}

        .message{{padding:20px 30px;border-radius:15px;margin:20px 0;font-size:1.1em;font-weight:500;text-align:center;}}
        .success{{background:rgba(74,222,128,0.2);color:#4ade80;border:2px solid #4ade80;}}
        .error{{background:rgba(239,68,68,0.2);color:#f87171;border:2px solid #f87171;}}

        .stats-bar{{background:rgba(255,255,255,0.1);backdrop-filter:blur(15px);padding:25px 30px;border-radius:20px;margin-bottom:50px;text-align:center;border:1px solid rgba(255,255,255,0.2);}}
        .news-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(400px,1fr));gap:35px;}}
        .news-card{{background:rgba(255,255,255,0.08);backdrop-filter:blur(25px);padding:40px;border-radius:25px;border:1px solid rgba(255,255,255,0.18);transition:all 0.4s;position:relative;overflow:hidden;}}
        .news-card::before{{content:'';position:absolute;top:0;left:0;right:0;height:4px;background:linear-gradient(90deg,#4ade80,#60a5fa);}}
        .news-card:hover{{transform:translateY(-10px);box-shadow:0 30px 60px rgba(0,0,0,0.4);border-color:rgba(74,222,128,0.4);}}
        .news-card h3{{color:#e2e8f0;font-size:1.6em;margin-bottom:20px;line-height:1.4;}}
        .news-card h3 a{{color:#e2e8f0;text-decoration:none;font-weight:600;}}
        .news-card h3 a:hover{{color:#60a5fa;text-shadow:0 0 15px rgba(96,165,250,0.6);}}
        .news-card p{{color:#94a3b8;margin:0;font-size:1.05em;}}
        @media(max-width:768px){{.news-grid{{grid-template-columns:1fr;gap:25px;}}.header h1{{font-size:2.8em;}}.url-form{{flex-direction:column;}}.url-form input{{min-width:auto;}}}}
    </style>
</head>
<body>
    <div class="dashboard">
        <header class="header">
            <h1>📰 AI News Dashboard</h1>
            <p>Paste URL → AI Rewrites → Perfect Blog Post! 🚀</p>
        </header>

        <section class="url-input-section">
            <h2>➕ Generate New Article</h2>
            <form method="POST" class="url-form">
                <input type="url" name="news_url" placeholder="https://bbc.com/news/..." required>
                <button type="submit">🚀 Generate Blog Post</button>
            </form>
        </section>

        {f'<div class="message success">{message}</div>' if message and "SUCCESS" in message else (f'<div class="message error">{message}</div>' if message else '')}

        <div class="stats-bar">
            <strong>📊 Articles: {len(articles)} | Processed URLs: {total_urls} | Powered by Ollama AI</strong>
        </div>
        
        <div class="news-grid">{articles_html}</div>
    </div>
</body>
</html>'''
    
    return render_template_string(html_template)

# FIXED ROUTE - Serves ALL article files perfectly
@app.route('/<path:filename>')
def serve_article(filename):
    """Serve article pages from pages/ folder"""
    article_path = os.path.join('pages', filename)
    if os.path.exists(article_path) and filename.startswith('article-'):
        return send_from_directory('pages', filename)
    return redirect(url_for('index'))

if __name__ == "__main__":
    print("🚀 Starting AI News Dashboard...")
    print("📱 Open: http://localhost:5000")
    print("✅ Article links FIXED - Click cards!")
    print("💾 database.json prevents duplicates")
    app.run(debug=True, port=5000, host='0.0.0.0')
