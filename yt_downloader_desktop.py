#!/usr/bin/env python3
"""
Обёртка для запуска YT-Downloader App в виде полноценного настольного
приложения Windows 11 (без чёрного консольного окна, с автооткрытием окна).
"""

import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import ThreadingHTTPServer

import yt_downloader_app_v3 as core


def wait_for_server(url: str, timeout: float = 10.0) -> bool:
    """Ожидает готовности локального HTTP-сервера."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/status", timeout=0.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def open_as_desktop_window(url: str):
    """
    Открывает интерфейс в режиме отдельного окна приложения (--app=...),
    используя встроенный в Windows 11 Microsoft Edge или Google Chrome.
    """
    browser_candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]

    for browser_exe in browser_candidates:
        if browser_exe and os.path.isfile(browser_exe):
            try:
                subprocess.Popen(
                    [browser_exe, f"--app={url}", "--window-size=920,860"],
                    creationflags=core.subprocess_creationflags(),
                )
                return
            except Exception:
                pass

    # Запасной вариант — стандартный браузер
    webbrowser.open(url)


def launch_ui_when_ready(url: str):
    """Запускает окно интерфейса сразу после старта сервера."""
    if wait_for_server(url):
        open_as_desktop_window(url)


def main():
    port = core.find_free_port(core.DEFAULT_PORT)
    url = f"http://{core.HOST}:{port}"

    server = ThreadingHTTPServer((core.HOST, port), core.AppHandler)

    ui_thread = threading.Thread(target=launch_ui_when_ready, args=(url,), daemon=True)
    ui_thread.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()