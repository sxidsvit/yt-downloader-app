# 🎬 YT-Downloader App

A local single-page web application (browser GUI) written in Python for easily downloading YouTube videos with selectable audio tracks (languages) and video resolutions using **yt-dlp** and **FFmpeg**.

Requires no third-party Python packages—both the server and the web interface run purely on the Python 3 standard library. Can be launched directly from Python or packaged into a standalone **Windows 11 desktop `.exe` application**.

## ✨ Key Features

* **Automatic Audio Track Detection:** Automatically parses all available audio tracks (original, Russian, English, etc.) with human-readable labels as soon as you paste a video link.
* **Video Resolution Selection:** Download the best available quality or pick a specific resolution (`1080p`, `720p`, etc.).
* **Automatic MP4 Merging:** Downloads the selected video and audio streams separately and merges them seamlessly via `FFmpeg`.
* **Clean Local Web UI & Standalone Windows 11 App:** Launches via `.bat` script in your browser at `http://127.0.0.1:8765`, or runs as a windowless standalone desktop app (`YT-Downloader.exe`).
* **`cookies.txt` Support:** Automatically detects `cookies.txt` (located next to the script/`.exe` or specified via the `YT_COOKIES_FILE` environment variable) to bypass YouTube bot/age restrictions.
* **End-to-End (E2E) Testing (CI/CD):** Automated browser testing in headless Chromium powered by Playwright and GitHub Actions.

## 🏗 Application Architecture

The diagram below illustrates how the local server `yt_downloader_app_v3.py` works, interacts with the browser UI, and processes streams in the background using `yt-dlp` and `FFmpeg`:

![YT-Downloader App Architecture](./infographic/how%20the%20script%20yt_downloader_app_v3_2.py%20works.jpg)

## 🚀 Quick Start (Windows)

### 1. Prerequisites

Make sure the following tools are installed and available in your system `PATH` (or placed in `C:\Tools` / next to the script):

* **Python 3.10+**
* **yt-dlp** (`yt-dlp.exe`)
* **FFmpeg** (`ffmpeg.exe`)
* *(Optional)* **Deno** or **Node.js** — recommended for solving YouTube JS challenges.

### 2. Running from Source

1. Clone the repository or download the project files:
   ```bash
   git clone https://github.com/sxidsvit/yt-downloader-app.git
   cd yt-downloader-app
   ```
2. Double-click **`yt_downloader_app.bat`** (or run `python yt_downloader_app_v3.py` in your terminal).
3. Your browser will automatically open the interface at `http://127.0.0.1:8765`.
4. Downloaded files are saved to `~/Downloads/YT-DLP-UI`.

---

## 💻 Building Standalone Windows 11 App (`.exe`)

You can package the application into a standalone Windows 11 executable (`YT-Downloader.exe`) that launches in a dedicated app window without a console terminal:

1. Ensure `yt_downloader_app_v3.py`, `yt_downloader_desktop.py`, and `build_windows_app.bat` are in the same folder.
2. Double-click **`build_windows_app.bat`**.
3. The script will automatically:
   * Install/upgrade `PyInstaller`.
   * Compile `yt_downloader_desktop.py` into `dist\YT-Downloader.exe` (windowed mode, no console window).
   * Copy `yt-dlp.exe`, `ffmpeg.exe`, and `cookies.txt` (if present in the project folder or `C:\Tools`) into the `dist` directory.
4. Run **`dist\YT-Downloader.exe`** (do not launch `yt-dlp.exe` directly). You can create a Desktop shortcut or pin `YT-Downloader.exe` to the Windows 11 Start menu/Taskbar while keeping it inside the `dist` folder alongside `yt-dlp.exe` and `ffmpeg.exe`.

---

## 🧪 Automated E2E Testing (GitHub Actions)

The project includes a CI/CD pipeline (`.github/workflows/test_app.yml`) that spins up a test environment on every `push` or manual trigger, starts the local server, and verifies the full user workflow in a real browser via `test_e2e.py`:

![E2E Browser Test in GitHub Actions](./infographic/E2E%20Browser%20Test%20for%20YT-Downloader%20App.jpg)

### What the Test Verifies:

1. Automatic metadata probing triggered on URL `paste` into the input field.
2. Accurate retrieval of video metadata, available audio languages, and resolutions.
3. Selecting the Russian audio track (`ru`) and `1080p` video resolution.
4. Downloading streams, merging via `FFmpeg`, and verifying a non-empty `.mp4` file on disk.
5. Zero uncaught JavaScript errors in the browser console.

## 📁 Project Structure

```text
yt-downloader-app/
├── .github/workflows/
│   └── test_app.yml              # CI/CD workflow for GitHub Actions
├── infographic/                  # Architecture and CI/CD workflow diagrams
├── yt_downloader_app_v3.py       # Main HTTP server and web interface
├── yt_downloader_desktop.py      # Windowless Windows 11 desktop launcher wrapper
├── build_windows_app.bat         # PyInstaller build script for Windows 11 (.exe)
├── yt_downloader_app.bat         # Quick-launch script from Python source
├── test_e2e.py                   # End-to-end Playwright browser test
├── README.md                     # Project documentation (English)
└── README-RU.md                  # Project documentation (Russian)
```