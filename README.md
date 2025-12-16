# YouTube Downloader (YTDOWNLOAD)

A powerful, minimalistic, local web-based YouTube video downloader built with Python (Flask) and a clean HTML/JS frontend.

## 🚀 Features

*   **⭐ Best Quality Mode:** Automatically downloads the highest quality video and audio streams and merges them into a single MP4 file (requires `ffmpeg`).
*   **Minimalistic UI:** Clean, light-themed interface with compact elements for a distraction-free experience.
*   **Format Selection:** View all available video/audio formats with file sizes and "Audio" indicators (🔊/🔇).
*   **Real-time Progress:** Live progress bars for downloads and processing.
*   **In-Browser Playback:** Play downloaded videos directly in the browser immediately after downloading.
*   **Mac App Bundle:** specific configuration to build a standalone `.app` for macOS users.
*   **Smart Port Management:** Automatically handles local ports to avoid conflicts.

## 🛠️ Prerequisites

*   **Python 3.8+**
*   **FFmpeg** (Required for merging video+audio and format conversion)
    *   macOS: `brew install ffmpeg`
    *   Windows: Download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH.
    *   Linux: `sudo apt install ffmpeg`

## 📦 Installation

1.  **Clone the repository:**
    ```bash
    git clone https://github.com/yourusername/YTDOWNLOAD.git
    cd YTDOWNLOAD
    ```

2.  **Create a virtual environment (optional but recommended):**
    ```bash
    python3 -m venv venv
    source venv/bin/activate  # On Windows: venv\Scripts\activate
    ```

3.  **Install Python dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

## 🚀 Usage

### Running Locally (Python)

Run the application script:
```bash
python app.py
```
The application will automatically attempt to open your default web browser to the correct local URL (usually `http://127.0.0.1:5001`).

### Building the Mac App (macOS only)

You can package the application into a standalone `.app` that doesn't require the user to run Python commands manually.

1.  Ensure `pyinstaller` is installed (`pip install pyinstaller`).
2.  Run the build command:
    ```bash
    pyinstaller YouTubeDownloader.spec --clean
    ```
3.  The application will be created in the `dist/` folder: `dist/YouTubeDownloader.app`.

## 📂 Project Structure

*   `app.py`: Main Flask application backend handling downloads, socket events, and file serving.
*   `templates/index.html`: Frontend UI with WebSocket integration.
*   `YouTubeDownloader.spec`: PyInstaller configuration file.
*   `requirements.txt`: Python package dependencies.
*   `Downloads/`: Default directory where downloaded videos are saved.

## 📝 License

This project is open source. Feel free to modify and distribute.

## ⚠️ Disclaimer

This tool is for personal use only. Please respect YouTube's Terms of Service and copyright laws when downloading content.
