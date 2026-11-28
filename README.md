# 🎬 YT-Downloader App

A local single-page web application (browser GUI) written in Python for easily downloading YouTube videos with selectable audio tracks (languages) and video resolutions using **yt-dlp** and **FFmpeg**.

Requires no third-party Python packages—both the server and the web interface run purely on the Python 3 standard library.

---

## ✨ Key Features

* **Automatic Audio Track Detection:** Automatically parses all available audio tracks (original, Russian, English, etc.) with human-readable labels as soon as you paste a video link.
* **Video Resolution Selection:** Download the best available quality or pick a specific resolution (`1080p`, `720p`, etc.).
* **Automatic MP4 Merging:** Downloads the selected video and audio streams separately and merges them seamlessly via `FFmpeg`.
* **Clean Local Web UI:** Launches with a single click using a `.bat` file and opens directly in your browser at `http://127.0.0.1:8765`.
* **`cookies.txt` Support:** Automatically detects `cookies.txt` (located next to the script or specified via the `YT_COOKIES_FILE` environment variable) to bypass YouTube bot/age restrictions.
* **End-to-End (E2E) Testing (CI/CD):** Automated browser testing in headless Chromium powered by Playwright and GitHub Actions.

---

## 🏗 Application Architecture

The diagram below illustrates how the local server `yt_downloader_app_v3.py` works, interacts with the browser UI, and processes streams in the background using `yt-dlp` and `FFmpeg`:

![YT-Downloader App Architecture](./infographic/how%20the%20script%20yt_downloader_app_v3_2.py%20works.jpg)

---

## 🚀 Quick Start (Windows)

### 1. Prerequisites
Make sure the following tools are installed and available in your system `PATH` (or placed in `C:\Tools` / next to the script):
* **Python 3.10+**
* **yt-dlp** (`yt-dlp.exe`)
* **FFmpeg** (`ffmpeg.exe`)
* *(Optional)* **Deno** or **Node.js** — recommended for solving YouTube JS challenges.

### 2. Running the App
1. Clone the repository or download the project files:
   ```bash
   git clone https://github.com/sxidsvit/yt-downloader-app.git
   cd yt-downloader-app
   ```
2. Double-click **`yt_downloader_app.bat`** (or run `python yt_downloader_app_v3.py` in your terminal).
3. Your browser will automatically open the interface at `http://127.0.0.1:8765`.
4. Downloaded files are saved to `~/Downloads/YT-DLP-UI`.

---

## 🧪 Automated E2E Testing (GitHub Actions)

The project includes a CI/CD pipeline (`.github/workflows/test_app.yml`) that spins up a test environment on every `push` or manual trigger, starts the local server, and verifies the full user workflow in a real browser via `test_e2e.py`:

![E2E Browser Test Workflow in GitHub Actions](./infographic/E2E%20Browser%20Test%20for%20YT-Downloader%20App.jpg)

### What the Test Verifies:
1. Automatic metadata probing triggered on URL `paste` into the input field.
2. Accurate retrieval of video metadata, available audio languages, and resolutions.
3. Selecting the Russian audio track (`ru`) and `1080p` video resolution.
4. Downloading streams, merging via `FFmpeg`, and verifying a non-empty `.mp4` file on disk.
5. Zero uncaught JavaScript errors in the browser console.

---

## 📁 Project Structure

```text
yt-downloader-app/
├── .github/workflows/
│   └── test_app.yml            # CI/CD workflow for GitHub Actions
├── infographic/                # Architecture and CI/CD workflow diagrams
├── yt_downloader_app_v3.py     # Main HTTP server and web interface
├── yt_downloader_app.bat       # Quick-launch script for Windows
├── test_e2e.py                 # End-to-end Playwright browser test
└── README.md                   # Project documentation
```