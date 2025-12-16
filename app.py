import subprocess
import json
import logging
import threading
import uuid
import os
from flask import Flask, render_template, request, send_file
from flask_socketio import SocketIO, emit
import yt_dlp

# --- Logging Setup ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("download.log"),
        logging.StreamHandler()
    ]
)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
# Switch to threading mode for better compatibility with yt-dlp/blocking IO
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# Store active downloads
downloads = {}
downloads_lock = threading.Lock()

def get_yt_dlp_path():
    """Finds the path to the yt-dlp executable."""
    import sys
    import os

    # 1. Prefer yt-dlp in the current Python environment (e.g. venv)
    # This assumes a standard POSIX layout (bin/) or Windows (Scripts/)
    # Since we are on Mac, bin is likely, but let's check both for robustness.
    for bin_dir in ["bin", "Scripts"]:
        path = os.path.join(sys.prefix, bin_dir, "yt-dlp")
        if os.path.exists(path):
            try:
                subprocess.run([path, "--version"], check=True, capture_output=True)
                return path
            except (subprocess.CalledProcessError, FileNotFoundError):
                continue
    
    # 2. Check if `yt-dlp` exists in the system PATH
    try:
        subprocess.run(["yt-dlp", "--version"], check=True, capture_output=True)
        return "yt-dlp"
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass

    # 3. Fallback for common installation paths if it's not in the main PATH
    possible_paths = [
        "/usr/local/bin/yt-dlp",
        "/opt/homebrew/bin/yt-dlp",
    ]
    for path in possible_paths:
        try:
            subprocess.run([path, "--version"], check=True, capture_output=True)
            return path
        except (FileNotFoundError, subprocess.CalledProcessError):
            continue

    return None # yt-dlp not found

@app.route('/')
def index():
    """Renders the main page."""
    return render_template('index.html')

@app.route('/get_formats', methods=['POST'])
def get_formats():
    """Fetches available formats for a given YouTube URL."""
    url = request.json.get('url')
    if not url:
        return {"error": "URL is required"}, 400

    try:
        # Use yt-dlp Python API to get video metadata
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
        
        # Filter and format the data for the frontend
        formats = []
        for f in info.get('formats', []):
            # We only want formats that have both video and audio, or audio only/video only
            # and are available to be downloaded
            if f.get('url') and (f.get('filesize') or f.get('filesize_approx')):
                acodec = f.get('acodec', 'none')
                has_audio = acodec and acodec != 'none'
                
                formats.append({
                    "format_id": f.get('format_id'),
                    "ext": f.get('ext'),
                    "resolution": f.get('resolution') or f.get('acodec') or 'unknown',
                    "filesize": f.get('filesize') or f.get('filesize_approx'),
                    "note": f.get('format_note'),
                    "has_audio": has_audio,
                })
        
        # Sort by filesize descending
        formats.sort(key=lambda x: x['filesize'], reverse=True)
        
        return {"formats": formats, "title": info.get('title'), "url": url}
    except Exception as e:
        logging.error(f"Error fetching formats: {str(e)}")
        return {"error": f"Failed to fetch video data: {str(e)}"}, 500

def progress_hook(d, download_id):
    """Hook function to track download progress."""
    with downloads_lock:
        if download_id not in downloads:
            return
        
        # In threading mode, we don't need explicit yielding
        # socketio.sleep(0) 

        if d['status'] == 'downloading':
            downloaded = d.get('downloaded_bytes', 0)
            total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            
            if total > 0:
                percent = (downloaded / total) * 100
                speed = d.get('speed', 0)
                eta = d.get('eta', 0)
                
                downloads[download_id].update({
                    'status': 'downloading',
                    'progress': percent,
                    'downloaded': downloaded,
                    'total': total,
                    'speed': speed,
                    'eta': eta
                })
                
                # Emit progress update via WebSocket
                socketio.emit('download_progress', {
                    'download_id': download_id,
                    'progress': percent,
                    'downloaded': downloaded,
                    'total': total,
                    'speed': speed,
                    'eta': eta
                })
        
        elif d['status'] == 'finished':
            downloads[download_id]['status'] = 'processing'
            socketio.emit('download_progress', {
                'download_id': download_id,
                'status': 'processing',
                'progress': 100
            })

def download_video(download_id, url, format_id, title):
    """Download video in a separate thread."""
    try:
        # Create Downloads directory if it doesn't exist
        downloads_dir = os.path.join(os.getcwd(), 'Downloads')
        os.makedirs(downloads_dir, exist_ok=True)
        
        # Sanitize title for filename
        safe_title = "".join(c for c in title if c.isalnum() or c in (' ', '-', '_')).rstrip()
        output_template = os.path.join(downloads_dir, f'{safe_title}-{download_id[:8]}.%(ext)s')
        
        ydl_opts = {
            'format': format_id,
            'outtmpl': output_template,
            'progress_hooks': [lambda d: progress_hook(d, download_id)],
            'quiet': True,
            'no_warnings': True,
            # Fix for 416 Errors:
            'no_continue': True,
            'http_chunk_size': 10485760,
            # For merging video+audio
            'merge_output_format': 'mp4',
            # Delete source files after merge
            'keepvideo': False,
            'postprocessors': [{
                'key': 'FFmpegVideoRemuxer',
                'preferedformat': 'mp4',
            }],
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
        
        with downloads_lock:
            if download_id in downloads:
                downloads[download_id].update({
                    'status': 'completed',
                    'progress': 100,
                    'filename': os.path.basename(filename),
                    'filepath': filename
                })
        
        socketio.emit('download_complete', {
            'download_id': download_id,
            'filename': os.path.basename(filename)
        })
        
        logging.info(f"Download completed: {download_id}")
        
    except Exception as e:
        logging.error(f"Download error for {download_id}: {str(e)}")
        with downloads_lock:
            if download_id in downloads:
                downloads[download_id].update({
                    'status': 'error',
                    'error': str(e)
                })
        
        socketio.emit('download_error', {
            'download_id': download_id,
            'error': str(e)
        })

@socketio.on('start_download')
def handle_download(data):
    """Handle download request from client."""
    url = data.get('url')
    format_id = data.get('format_id')
    title = data.get('title', 'video')
    download_id = data.get('download_id')  # Get from client
    
    if not url or not format_id or not download_id:
        emit('download_error', {'error': 'Missing URL, format_id, or download_id'})
        return
    
    # Store download info
    with downloads_lock:
        downloads[download_id] = {
            'id': download_id,
            'url': url,
            'format_id': format_id,
            'title': title,
            'status': 'starting',
            'progress': 0
        }
    
    # Start download in background thread (Standard Thread)
    thread = threading.Thread(target=download_video, args=(download_id, url, format_id, title))
    thread.daemon = True
    thread.start()
    
    # Send confirmation to client
    emit('download_started', {
        'download_id': download_id,
        'title': title
    })

@app.route('/download_file/<download_id>')
def download_file(download_id):
    """Serve the downloaded file."""
    with downloads_lock:
        if download_id not in downloads:
            return "Download not found", 404
        
        download = downloads[download_id]
        if download['status'] != 'completed':
            return "Download not completed", 400
        
        filepath = download.get('filepath')
        if not filepath or not os.path.exists(filepath):
            return "File not found", 404
        
        return send_file(filepath, as_attachment=True, download_name=download['filename'])

@app.route('/play/<download_id>')
def play_file(download_id):
    """Serve the file for playback (inline)."""
    with downloads_lock:
        if download_id not in downloads:
            return "Download not found", 404
        
        download = downloads[download_id]
        if download['status'] != 'completed':
            return "Download not completed", 400
        
        filepath = download.get('filepath')
        if not filepath or not os.path.exists(filepath):
            return "File not found", 404
            
        # Determine mime type (simple guess)
        filename = download['filename']
        lower_name = filename.lower()
        mimetype = 'application/octet-stream'
        
        if lower_name.endswith('.mp4'):
            mimetype = 'video/mp4'
        elif lower_name.endswith('.webm'):
            mimetype = 'video/webm'
        elif lower_name.endswith('.mp3'):
            mimetype = 'audio/mpeg'
        elif lower_name.endswith('.m4a'):
            mimetype = 'audio/mp4'
        
        return send_file(filepath, mimetype=mimetype)

@app.route('/open_folder/<download_id>')
def open_folder(download_id):
    """Reveal the file in the OS file explorer."""
    with downloads_lock:
        if download_id not in downloads:
            return "Download not found", 404
        
        download = downloads[download_id]
        if download['status'] != 'completed':
            return "Download not completed", 400
        
        filepath = download.get('filepath')
        if not filepath or not os.path.exists(filepath):
            return "File not found", 404

    try:
        # macOS: 'open -R <path>' reveals in Finder
        # Windows: 'explorer /select,<path>'
        # Linux: 'xdg-open <path>' (opens file) or specific file manager
        
        # Detected OS is Mac based on context
        subprocess.run(['open', '-R', filepath], check=True)
        return "Opened in Finder", 200
    except Exception as e:
        logging.error(f"Failed to open folder: {e}")
        return f"Failed to open folder: {str(e)}", 500

if __name__ == '__main__':
    import webbrowser
    import sys
    import time
    
    PORT = 5001
    
    def kill_port(port):
        """Kill any process using the specified port, except ourselves."""
        my_pid = str(os.getpid())
        try:
            result = subprocess.run(
                ['lsof', '-ti', f':{port}'],
                capture_output=True,
                text=True
            )
            pids = result.stdout.strip().split('\n')
            for pid in pids:
                if pid and pid != my_pid:
                    try:
                        subprocess.run(['kill', '-9', pid], check=False)
                        logging.info(f"Killed process {pid} on port {port}")
                    except:
                        pass
        except Exception as e:
            logging.warning(f"Could not kill processes on port {port}: {e}")
    
    # Check if running as bundled app (PyInstaller)
    is_bundled = getattr(sys, 'frozen', False)
    
    # Kill any existing process on the port (except ourselves)
    kill_port(PORT)
    time.sleep(0.5)
    
    url = f'http://127.0.0.1:{PORT}'
    
    # Open browser after server starts
    def open_browser():
        time.sleep(2)  # Wait for server to fully start
        try:
            # Use subprocess for more reliable browser opening on macOS
            subprocess.run(['open', url], check=False)
        except:
            webbrowser.open(url)
    
    browser_thread = threading.Thread(target=open_browser)
    browser_thread.daemon = True
    browser_thread.start()
    
    print(f"Starting YouTube Downloader at {url}")
    logging.info(f"Starting YouTube Downloader at {url}")
    
    # Run server
    socketio.run(app, debug=False, port=PORT, allow_unsafe_werkzeug=True)


