import os, re, tempfile
from flask import Flask, request, jsonify, send_file, after_this_request
import yt_dlp

app = Flask(__name__, static_folder='.', static_url_path='')

PLATFORMS = {
    'youtube': r'(youtube\.com|youtu\.be)',
    'instagram': r'instagram\.com',
    'facebook': r'(facebook\.com|fb\.watch)',
    'tiktok': r'tiktok\.com',
    'x': r'(x\.com|twitter\.com)',
    'pinterest': r'(pinterest\.|pin\.it)',
    'snapchat': r'snapchat\.com'
}

def detect_platform(url):
    for k, pat in PLATFORMS.items():
        if re.search(pat, url, re.I):
            return k
    return None

@app.route('/')
def index():
    return app.send_static_file('index.html')

@app.route('/api/health')
def health():
    return jsonify({'ok': True, 'extractor': True})

@app.route('/api/analyze', methods=['POST'])
def analyze():
    data = request.get_json(force=True, silent=True) or {}
    text = data.get('text', '')
    m = re.search(r'https?://\S+', text)
    if not m:
        return jsonify({'error': 'INVALID_URL'})
    url = m.group(0)
    pl = detect_platform(url)
    if not pl:
        return jsonify({'error': 'UNSUPPORTED_PLATFORM'})

    ydl_opts = {'quiet': True, 'no_warnings': True, 'skip_download': True}
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            formats = []
            for f in info.get('formats', []):
                if f.get('vcodec') != 'none' and f.get('height'):
                    formats.append({
                        'h': f.get('height'),
                        'ext': 'mp4',
                        'size': f.get('filesize') or f.get('filesize_approx')
                    })
                elif f.get('acodec') != 'none' and f.get('vcodec') == 'none':
                    formats.append({
                        'audioOnly': True,
                        'ext': 'mp3',
                        'abr': f.get('abr') or 128,
                        'size': f.get('filesize') or f.get('filesize_approx')
                    })
            return jsonify({
                'status': 'OK',
                'platform': pl,
                'title': info.get('title', 'فيديو'),
                'formats': formats
            })
    except Exception:
        return jsonify({'error': 'EXTRACT_FAILED'})

@app.route('/api/download')
def download():
    url = request.args.get('url', '')
    mode = request.args.get('mode', 'video')
    height = request.args.get('h', '1080')
    if not url:
        return 'Missing URL', 400

    tmp_dir = tempfile.mkdtemp()
    out_tmpl = os.path.join(tmp_dir, '%(title).80s.%(ext)s')

    if mode == 'audio':
        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': out_tmpl,
            'quiet': True
        }
    else:
        ydl_opts = {
            'format': f'best[height<={height}][ext=mp4]/best[ext=mp4]/best',
            'outtmpl': out_tmpl,
            'quiet': True
        }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            if not os.path.exists(filename):
                files = os.listdir(tmp_dir)
                if files:
                    filename = os.path.join(tmp_dir, files[0])

        @after_this_request
        def cleanup(response):
            try:
                os.remove(filename)
                os.rmdir(tmp_dir)
            except Exception:
                pass
            return response

        return send_file(filename, as_attachment=True)
    except Exception as e:
        return f'Download failed: {str(e)}', 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
