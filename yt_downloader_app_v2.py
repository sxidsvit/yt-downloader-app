#!/usr/bin/env python3
"""
Локальное одностраничное веб-приложение (GUI в браузере) для yt-dlp + ffmpeg.
Не требует сторонних Python-библиотек — использует только стандартную библиотеку.

Как запустить:
1. Убедитесь, что установлены Python 3, yt-dlp и ffmpeg (и доступны в PATH).
2. Запустите в терминале: python yt_downloader_app_v2.py
3. Откройте в браузере: http://127.0.0.1:8765
"""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def get_app_base_dir() -> Path:
    """Возвращает папку, где лежит .exe или .py скрипт."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resolve_cookies_file() -> str | None:
    """Ищет файл cookies.txt рядом с приложением или через переменную окружения."""
    env_path = os.environ.get("YT_COOKIES_FILE", "").strip()
    candidates = []
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend([
        get_app_base_dir() / "cookies.txt",
        Path.cwd() / "cookies.txt",
    ])
    for candidate in candidates:
        if candidate and candidate.is_file() and candidate.stat().st_size > 0:
            return str(candidate)
    return None


def resolve_js_runtime() -> str | None:
    """Возвращает аргумент --js-runtimes для yt-dlp, если в системе есть node или deno."""
    if shutil.which("deno"):
        return "deno"
    if shutil.which("node"):
        return "node"
    return None
def resolve_tool(tool_name: str) -> str:
    """Находит путь к yt-dlp или ffmpeg (в PATH, рядом с приложением или в C:\\Tools)."""
    candidates = []
    if os.name == "nt":
        exe_name = tool_name if tool_name.lower().endswith(".exe") else f"{tool_name}.exe"
        candidates.extend([
            get_app_base_dir() / exe_name,
            Path(r"C:\Tools") / exe_name,
        ])
        which_path = shutil.which(exe_name) or shutil.which(tool_name)
        if which_path:
            candidates.append(Path(which_path))
    else:
        which_path = shutil.which(tool_name)
        if which_path:
            candidates.append(Path(which_path))

    for candidate in candidates:
        if candidate and candidate.exists():
            return str(candidate)
    return tool_name


def subprocess_creationflags() -> int:
    """Скрывает лишние консольные окна дочерних процессов в Windows."""
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return subprocess.CREATE_NO_WINDOW
    return 0


DOWNLOAD_DIR = Path.home() / "Downloads" / "YT-DLP-UI"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Словарь человекочитаемых названий языков по ISO-кодам
LANG_NAMES = {
    "ru": "Русский (ru)",
    "en": "Английский (en)",
    "en-US": "Английский — США (en-US)",
    "en-GB": "Английский — Великобритания (en-GB)",
    "uk": "Украинский (uk)",
    "de": "Немецкий (de)",
    "fr": "Французский (fr)",
    "es": "Испанский (es)",
    "it": "Итальянский (it)",
    "pt": "Португальский (pt)",
    "ja": "Японский (ja)",
    "ko": "Корейский (ko)",
    "zh": "Китайский (zh)",
    "ar": "Арабский (ar)",
    "hi": "Хинди (hi)",
    "tr": "Турецкий (tr)",
    "pl": "Польский (pl)",
    "orig": "Оригинальная дорожка",
}

# Хранилище состояний фоновых задач загрузки
TASKS = {}
TASKS_LOCK = threading.Lock()


def check_dependencies():
    """Проверяет наличие yt-dlp, ffmpeg и cookies.txt."""
    yt_path = resolve_tool("yt-dlp")
    ff_path = resolve_tool("ffmpeg")
    yt_ok = Path(yt_path).exists() or shutil.which("yt-dlp") is not None
    ff_ok = Path(ff_path).exists() or shutil.which("ffmpeg") is not None
    cookies_path = resolve_cookies_file()
    return {
        "yt_dlp": yt_ok,
        "ffmpeg": ff_ok,
        "cookies_loaded": cookies_path is not None,
        "download_dir": str(DOWNLOAD_DIR),
    }


def find_free_port(preferred_port: int = DEFAULT_PORT) -> int:
    """Возвращает предпочтительный порт, если он свободен, иначе первый свободный."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        if sock.connect_ex((HOST, preferred_port)) != 0:
            return preferred_port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def open_folder_in_explorer(folder_path: str):
    """Открывает папку со скачанными файлами в проводнике Windows."""
    target = Path(folder_path)
    if target.is_file():
        target = target.parent
    target.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(target))  # type: ignore[attr-defined]
    else:
        opener = "open" if shutil.which("open") else "xdg-open"
        if opener:
            subprocess.Popen([opener, str(target)])


def format_lang_label(code: str) -> str:
    """Возвращает читаемое название языка по коду дорожки."""
    if not code:
        return "По умолчанию / Оригинал"
    base = code.split("-")[0]
    if code in LANG_NAMES:
        return LANG_NAMES[code]
    if base in LANG_NAMES:
        return f"{LANG_NAMES[base].split(' (')[0]} ({code})"
    return f"Язык: {code}"


def probe_video_info(url: str) -> dict:
    """Запрашивает у yt-dlp метаданные видео и список доступных аудиодорожек/языков."""
    yt_bin = resolve_tool("yt-dlp")
    cookies_file = resolve_cookies_file()
    js_runtime = resolve_js_runtime()

    base_cmd = [yt_bin, "--dump-single-json", "--no-playlist", "--no-warnings"]
    if js_runtime:
        base_cmd.extend(["--js-runtimes", js_runtime])
    if cookies_file:
        base_cmd.extend([
            "--cookies",
            cookies_file,
            "--extractor-args",
            "youtube:player_client=tv,web_safari,default",
        ])

    proc = subprocess.run(
        base_cmd + [url],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        creationflags=subprocess_creationflags(),
    )
    if proc.returncode != 0:
        # Повторная попытка с --ignore-no-formats-error, если yt-dlp отфильтровал форматы по умолчанию
        proc_fallback = subprocess.run(
            base_cmd + ["--ignore-no-formats-error", url],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            creationflags=subprocess_creationflags(),
        )
        if proc_fallback.returncode != 0 or not proc_fallback.stdout.strip():
            err = proc.stderr.strip() or proc_fallback.stderr.strip() or "Не удалось получить информацию о видео."
            raise RuntimeError(err)
        proc = proc_fallback

    data = json.loads(proc.stdout)
    formats = data.get("formats") or []

    # Собираем уникальные языки аудиодорожек
    languages = {}
    resolutions = set()

    for fmt in formats:
        vcodec = fmt.get("vcodec")
        acodec = fmt.get("acodec")
        height = fmt.get("height")

        if vcodec and vcodec != "none" and height:
            resolutions.add(int(height))

        if acodec and acodec != "none":
            lang = fmt.get("language") or "orig"
            lang_pref = fmt.get("language_preference") or 0
            abr = fmt.get("abr") or fmt.get("tbr") or 0
            note = fmt.get("format_note") or ""

            if lang not in languages:
                languages[lang] = {
                    "code": lang,
                    "label": format_lang_label(lang),
                    "note": note,
                    "is_original": "original" in note.lower() or lang == "orig",
                    "max_abr": abr,
                    "pref": lang_pref,
                }
            else:
                if abr > languages[lang]["max_abr"]:
                    languages[lang]["max_abr"] = abr
                if "original" in note.lower():
                    languages[lang]["is_original"] = True

    if not resolutions and not languages:
        diag = proc.stderr.strip() or "YouTube не вернул ни одного видео- или аудиопотока (только превью)."
        raise RuntimeError(f"Потоки не найдены: {diag}")

    lang_list = sorted(
        languages.values(),
        key=lambda x: (not x["is_original"], x["label"]),
    )
    if not lang_list:
        lang_list = [
            {
                "code": "auto",
                "label": "Автоматическая / единственная дорожка",
                "note": "",
                "is_original": True,
                "max_abr": 0,
            }
        ]

    sorted_res = sorted(resolutions, reverse=True)

    return {
        "title": data.get("title") or "Без названия",
        "uploader": data.get("uploader") or "",
        "duration": data.get("duration") or 0,
        "thumbnail": data.get("thumbnail") or "",
        "languages": lang_list,
        "resolutions": sorted_res,
    }


def update_task(task_id: str, **kwargs):
    """Потокобезопасно обновляет состояние задачи."""
    with TASKS_LOCK:
        if task_id in TASKS:
            TASKS[task_id].update(kwargs)


def append_log(task_id: str, line: str):
    """Добавляет строку в лог задачи."""
    with TASKS_LOCK:
        if task_id in TASKS:
            TASKS[task_id]["logs"].append(line)
            if len(TASKS[task_id]["logs"]) > 120:
                TASKS[task_id]["logs"] = TASKS[task_id]["logs"][-120:]


def run_download_worker(task_id: str, url: str, lang: str, max_height: str):
    """Выполняет загрузку видео, аудиодорожки нужного языка и склейку через ffmpeg."""
    try:
        update_task(
            task_id,
            status="running",
            stage="video",
            stage_text="Этап 1/3: Подготовка и загрузка видеодорожки...",
            progress=5,
        )

        # Формируем селектор форматов
        if max_height and max_height != "best":
            video_sel = f"bv*[height<={max_height}]"
        else:
            video_sel = "bv*"

        if lang and lang not in ("auto", "orig"):
            if "-" in lang:
                audio_sel = f"ba[language={lang}]/ba[language^={lang.split('-')[0]}]/ba"
            else:
                audio_sel = f"ba[language={lang}]/ba[language^={lang}-]/ba[language^={lang}]/ba"
        elif lang == "orig":
            audio_sel = "ba[format_note*=original]/ba[language=orig]/ba"
        else:
            audio_sel = "ba"

        format_expr = f"{video_sel}+{audio_sel}/b"
        output_tpl = str(DOWNLOAD_DIR / "%(title).120s [%(id)s].%(ext)s")
        yt_bin = resolve_tool("yt-dlp")
        ffmpeg_bin = resolve_tool("ffmpeg")
        ffmpeg_loc = str(Path(ffmpeg_bin).parent) if ("\\" in ffmpeg_bin or "/" in ffmpeg_bin) else ffmpeg_bin
        cookies_file = resolve_cookies_file()
        js_runtime = resolve_js_runtime()

        cmd = [
            yt_bin,
            "--newline",
            "--no-playlist",
            "--ffmpeg-location",
            ffmpeg_loc,
        ]
        if js_runtime:
            cmd.extend(["--js-runtimes", js_runtime])
        if cookies_file:
            cmd.extend([
                "--cookies",
                cookies_file,
                "--extractor-args",
                "youtube:player_client=tv,web_safari,default",
            ])

        cmd.extend([
            "-f",
            format_expr,
            "--merge-output-format",
            "mp4",
            "-o",
            output_tpl,
            url,
        ])

        append_log(task_id, f"Команда: {' '.join(cmd)}")

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=subprocess_creationflags(),
        )

        destination_count = 0
        final_file = None

        for raw_line in process.stdout:
            line = raw_line.strip()
            if not line:
                continue
            append_log(task_id, line)

            if "[download] Destination:" in line:
                destination_count += 1
                if destination_count == 1:
                    update_task(
                        task_id,
                        stage="video",
                        stage_text="Этап 1/3: Скачивание видеодорожки...",
                    )
                else:
                    update_task(
                        task_id,
                        stage="audio",
                        stage_text=f"Этап 2/3: Скачивание аудиодорожки ({lang})...",
                    )

            match_pct = re.search(r"\[download\]\s+(\d+(?:\.\d+)?)%", line)
            if match_pct:
                pct = float(match_pct.group(1))
                if destination_count <= 1:
                    overall = min(45, int(pct * 0.45))
                else:
                    overall = min(85, 45 + int(pct * 0.40))
                update_task(task_id, progress=overall)

            if "[Merger]" in line or "Merging formats into" in line:
                update_task(
                    task_id,
                    stage="merge",
                    stage_text="Этап 3/3: Объединение видео и аудио через FFmpeg...",
                    progress=90,
                )
                m_out = re.search(r'Merging formats into "(.+)"', line)
                if m_out:
                    final_file = m_out.group(1)

            if "[download]" in line and "has already been downloaded" in line:
                m_exist = re.search(r"\[download\]\s+(.+?)\s+has already been downloaded", line)
                if m_exist:
                    final_file = m_exist.group(1)

        rc = process.wait()
        if rc != 0:
            raise RuntimeError(f"yt-dlp завершился с кодом ошибки {rc}. Проверьте журнал ниже.")

        update_task(
            task_id,
            status="done",
            stage="done",
            stage_text="Готово! Видео и выбранная аудиодорожка успешно объединены.",
            progress=100,
            output_file=final_file or str(DOWNLOAD_DIR),
        )
    except Exception as exc:
        update_task(
            task_id,
            status="error",
            stage="error",
            stage_text=f"Ошибка: {exc}",
        )


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>YT-DLP + FFmpeg — Загрузчик с выбором языка</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen font-sans antialiased">
  <div class="max-w-3xl mx-auto px-4 py-8 sm:py-12">
    <!-- Заголовок -->
    <div class="mb-8">
      <div class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-500/10 border border-indigo-500/30 text-indigo-300 text-xs font-medium mb-3">
        <span>yt-dlp + ffmpeg</span>
        <span>•</span>
        <span>Локальный интерфейс</span>
      </div>
      <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white">
        Загрузка видео с YouTube с выбором языка
      </h1>
      <p class="text-slate-400 text-sm sm:text-base mt-2">
        Вставьте ссылку на ролик — приложение автоматически определит доступные звуковые дорожки, скачает видео, аудио и объединит их в MP4.
      </p>
    </div>

    <!-- Статус зависимостей -->
    <div id="depsBanner" class="hidden mb-6 p-4 rounded-xl border text-sm"></div>

    <!-- Основная карточка -->
    <div class="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 sm:p-7 shadow-xl space-y-6">
      <!-- Шаг 1: Ввод URL -->
      <div>
        <label for="urlInput" class="block text-sm font-medium text-slate-300 mb-2">
          1. Ссылка на видео YouTube
        </label>
        <div class="flex flex-col sm:flex-row gap-3">
          <input
            id="urlInput"
            type="url"
            placeholder="https://www.youtube.com/watch?v=..."
            class="flex-1 rounded-xl bg-slate-950 border border-slate-700 px-4 py-3 text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
          />
          <button
          id="analyzeBtn"
          type="button"
          onclick="window.handleAnalyzeClick && window.handleAnalyzeClick()"
          class="px-5 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed font-medium text-white transition cursor-pointer"
        >
          Проверить языки
        </button>
      </div>
      <p id="analyzeHint" class="text-xs text-slate-500 mt-2">
        Подсказка: после вставки ссылки анализ доступных языков запускается автоматически.
      </p>
    </div>

    <!-- Индикатор анализа -->
      <div id="analyzingBox" class="hidden items-center gap-3 p-4 rounded-xl bg-slate-950/80 border border-slate-800">
        <div class="w-5 h-5 border-2 border-indigo-400 border-t-transparent rounded-full animate-spin"></div>
        <span class="text-sm text-slate-300">Получаем список видеопотоков и доступных языков аудиодорожек...</span>
      </div>

      <!-- Сообщение об ошибке анализа -->
      <div id="analyzeError" class="hidden p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm"></div>

      <!-- Шаг 2: Карточка видео + Выбор языка -->
      <div id="optionsSection" class="hidden space-y-5 pt-2 border-t border-slate-800">
        <div class="flex flex-col sm:flex-row gap-4 items-start bg-slate-950/70 p-4 rounded-xl border border-slate-800/80">
          <img
            id="videoThumb"
            src=""
            alt="Превью видео"
            class="w-full sm:w-40 h-24 object-cover rounded-lg bg-slate-800 shrink-0"
            onerror="this.style.display='none'"
          />
          <div class="min-w-0 flex-1">
            <h2 id="videoTitle" class="font-semibold text-white text-base leading-snug line-clamp-2"></h2>
            <p id="videoMeta" class="text-xs text-slate-400 mt-1"></p>
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label for="langSelect" class="block text-sm font-medium text-slate-300 mb-2">
              2. Выберите язык аудиодорожки
            </label>
            <select
              id="langSelect"
              class="w-full rounded-xl bg-slate-950 border border-slate-700 px-4 py-3 text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            ></select>
          </div>

          <div>
            <label for="resSelect" class="block text-sm font-medium text-slate-300 mb-2">
              3. Качество видео
            </label>
            <select
              id="resSelect"
              class="w-full rounded-xl bg-slate-950 border border-slate-700 px-4 py-3 text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            ></select>
          </div>
        </div>

        <button
          id="downloadBtn"
          type="button"
          class="w-full py-3.5 px-6 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 disabled:cursor-not-allowed font-semibold text-white shadow-lg shadow-emerald-950/50 transition cursor-pointer"
        >
          Скачать и объединить в MP4
        </button>
      </div>

      <!-- Шаг 3: Прогресс и этапы -->
      <div id="progressSection" class="hidden space-y-4 pt-4 border-t border-slate-800">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2.5">
            <span id="stageSpinner" class="w-4 h-4 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin"></span>
            <span id="stageTitle" class="text-sm font-medium text-slate-200">Подготовка...</span>
          </div>
          <span id="progressPct" class="text-sm font-mono text-emerald-400">0%</span>
        </div>

        <!-- Полоса прогресса -->
        <div class="w-full h-3 bg-slate-950 rounded-full overflow-hidden border border-slate-800">
          <div id="progressBar" class="h-full bg-gradient-to-r from-indigo-500 to-emerald-500 transition-all duration-300" style="width: 0%"></div>
        </div>

        <!-- Визуальные шаги -->
        <div class="grid grid-cols-3 gap-2 text-xs">
          <div id="stepVideo" class="p-2.5 rounded-lg border border-slate-800 bg-slate-950/60 text-slate-400 text-center">
            1. Видеодорожка
          </div>
          <div id="stepAudio" class="p-2.5 rounded-lg border border-slate-800 bg-slate-950/60 text-slate-400 text-center">
            2. Аудиодорожка
          </div>
          <div id="stepMerge" class="p-2.5 rounded-lg border border-slate-800 bg-slate-950/60 text-slate-400 text-center">
            3. Склейка FFmpeg
          </div>
        </div>

        <!-- Результат -->
        <div id="resultBox" class="hidden p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-200 text-sm space-y-3">
          <div id="resultText"></div>
          <div class="flex flex-wrap gap-2 pt-1">
            <button id="resultOpenFolderBtn" type="button" class="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium cursor-pointer">
              Открыть папку с файлом
            </button>
            <button id="resultNextBtn" type="button" class="px-3.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium cursor-pointer">
              Скачать еще видео
            </button>
          </div>
        </div>

        <!-- Лог выполнения -->
        <details class="group">
          <summary class="text-xs text-slate-400 hover:text-slate-300 cursor-pointer select-none">
            Показать технический журнал yt-dlp / ffmpeg
          </summary>
          <pre id="logsBox" class="mt-2 p-3 rounded-xl bg-slate-950 border border-slate-800 text-[11px] text-slate-400 max-h-48 overflow-y-auto whitespace-pre-wrap font-mono"></pre>
        </details>
      </div>
    </div>

    <p id="folderFooter" class="text-xs text-slate-500 mt-4 text-center"></p>
  </div>

  <script>
    (function () {
      const urlInput = document.getElementById("urlInput");
      const analyzeBtn = document.getElementById("analyzeBtn");
      const analyzingBox = document.getElementById("analyzingBox");
      const analyzeError = document.getElementById("analyzeError");
      const optionsSection = document.getElementById("optionsSection");
      const videoThumb = document.getElementById("videoThumb");
      const videoTitle = document.getElementById("videoTitle");
      const videoMeta = document.getElementById("videoMeta");
      const langSelect = document.getElementById("langSelect");
      const resSelect = document.getElementById("resSelect");
      const downloadBtn = document.getElementById("downloadBtn");
      const progressSection = document.getElementById("progressSection");
      const stageSpinner = document.getElementById("stageSpinner");
      const stageTitle = document.getElementById("stageTitle");
      const progressPct = document.getElementById("progressPct");
      const progressBar = document.getElementById("progressBar");
      const stepVideo = document.getElementById("stepVideo");
      const stepAudio = document.getElementById("stepAudio");
      const stepMerge = document.getElementById("stepMerge");
      const resultBox = document.getElementById("resultBox");
      const resultText = document.getElementById("resultText");
      const resultOpenFolderBtn = document.getElementById("resultOpenFolderBtn");
      const resultNextBtn = document.getElementById("resultNextBtn");
      const logsBox = document.getElementById("logsBox");
      const depsBanner = document.getElementById("depsBanner");
      const folderFooter = document.getElementById("folderFooter");
      const appOrigin = window.location.origin;

      let lastAnalyzedUrl = "";
      let lastOutputFile = "";
      let pollTimer = null;

      function showError(msg) {
        if (!analyzeError) return;
        analyzeError.textContent = msg;
        analyzeError.classList.remove("hidden");
      }

      window.addEventListener("error", (event) => {
        showError("Ошибка скрипта страницы: " + (event.message || "неизвестная ошибка"));
      });

      window.addEventListener("unhandledrejection", (event) => {
        const reason = event.reason && event.reason.message ? event.reason.message : String(event.reason || "сбой запроса");
        showError("Ошибка выполнения: " + reason);
      });

      function escapeHtml(value) {
        return String(value ?? "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }

      async function openFolder(targetPath) {
        try {
          await fetch(`${appOrigin}/api/open-folder`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: targetPath || "" }),
          });
        } catch (err) {
          console.error(err);
        }
      }

      async function initStatus() {
        try {
          const res = await fetch(`${appOrigin}/api/status`);
          const data = await res.json();
          const cookiesBadge = data.cookies_loaded
            ? ' • <span class="text-emerald-400">cookies.txt подключен</span>'
            : '';
          folderFooter.innerHTML = `
            <span>Папка сохранения: <code class="text-slate-400">${escapeHtml(data.download_dir)}</code>${cookiesBadge}</span>
            <button id="openFolderBtn" type="button" class="ml-2 text-indigo-400 hover:text-indigo-300 underline cursor-pointer">
              Открыть папку
            </button>
          `;
          const openBtn = document.getElementById("openFolderBtn");
          if (openBtn) {
            openBtn.addEventListener("click", () => openFolder(data.download_dir));
          }
          if (!data.yt_dlp || !data.ffmpeg) {
            depsBanner.classList.remove("hidden");
            depsBanner.className = "mb-6 p-4 rounded-xl border border-amber-500/40 bg-amber-500/10 text-amber-200 text-sm";
            depsBanner.textContent = "Внимание: не найдены yt-dlp или ffmpeg в PATH / C:\\Tools.";
          }
        } catch (err) {
          console.error(err);
        }
      }

      async function analyzeUrl() {
        const url = (urlInput ? urlInput.value : "").trim();
        if (!url) {
          showError("Вставьте ссылку на видео YouTube.");
          return;
        }
        lastAnalyzedUrl = url;
        if (analyzeError) analyzeError.classList.add("hidden");
        if (optionsSection) optionsSection.classList.add("hidden");
        if (analyzingBox) {
          analyzingBox.classList.remove("hidden");
          analyzingBox.classList.add("flex");
        }
        if (analyzeBtn) analyzeBtn.disabled = true;

        try {
          const res = await fetch(`${appOrigin}/api/probe`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url }),
          });
          const data = await res.json();
          if (!res.ok) {
            throw new Error(data.error || "Не удалось получить данные о видео");
          }

          videoTitle.textContent = data.title || "Без названия";
          videoMeta.textContent = data.uploader || "";
          if (data.thumbnail) {
            videoThumb.src = data.thumbnail;
            videoThumb.style.display = "block";
          } else {
            videoThumb.style.display = "none";
          }

          langSelect.innerHTML = "";
          (data.languages || []).forEach((item) => {
            const opt = document.createElement("option");
            opt.value = item.code;
            opt.textContent = item.label;
            langSelect.appendChild(opt);
          });

          resSelect.innerHTML = '<option value="best">Максимальное доступное</option>';
          (data.resolutions || []).forEach((h) => {
            const opt = document.createElement("option");
            opt.value = String(h);
            opt.textContent = `${h}p`;
            resSelect.appendChild(opt);
          });

          optionsSection.classList.remove("hidden");
        } catch (err) {
          showError(err.message || "Ошибка при анализе видео");
        } finally {
          if (analyzingBox) {
            analyzingBox.classList.add("hidden");
            analyzingBox.classList.remove("flex");
          }
          if (analyzeBtn) analyzeBtn.disabled = false;
        }
      }

      window.handleAnalyzeClick = analyzeUrl;

      function setStepStyle(el, state) {
        if (state === "active") {
          el.className = "p-2.5 rounded-lg border border-indigo-500/50 bg-indigo-500/15 text-indigo-200 font-medium text-center";
        } else if (state === "done") {
          el.className = "p-2.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 text-center";
        } else {
          el.className = "p-2.5 rounded-lg border border-slate-800 bg-slate-950/60 text-slate-400 text-center";
        }
      }

      async function startDownload() {
        const url = urlInput.value.trim();
        const lang = langSelect.value;
        const maxHeight = resSelect.value;
        if (!url) return;

        if (pollTimer) clearInterval(pollTimer);
        downloadBtn.disabled = true;
        analyzeBtn.disabled = true;
        resultBox.classList.add("hidden");
        progressSection.classList.remove("hidden");
        stageSpinner.classList.remove("hidden");
        progressBar.style.width = "3%";
        progressPct.textContent = "3%";
        stageTitle.textContent = "Запуск задачи загрузки...";
        logsBox.textContent = "";

        setStepStyle(stepVideo, "active");
        setStepStyle(stepAudio, "idle");
        setStepStyle(stepMerge, "idle");

        try {
          const res = await fetch(`${appOrigin}/api/download`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url, lang, max_height: maxHeight }),
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data.error || "Не удалось запустить загрузку");

          const taskId = data.task_id;
          pollTimer = setInterval(() => pollTask(taskId), 800);
        } catch (err) {
          stageSpinner.classList.add("hidden");
          stageTitle.textContent = "Ошибка запуска: " + err.message;
          downloadBtn.disabled = false;
          analyzeBtn.disabled = false;
        }
      }

      async function pollTask(taskId) {
        try {
          const res = await fetch(`${appOrigin}/api/task?id=${encodeURIComponent(taskId)}`);
          const task = await res.json();
          if (!res.ok) return;

          progressBar.style.width = `${task.progress}%`;
          progressPct.textContent = `${task.progress}%`;
          stageTitle.textContent = task.stage_text;
          logsBox.textContent = (task.logs || []).join("\n");
          logsBox.scrollTop = logsBox.scrollHeight;

          if (task.stage === "video") {
            setStepStyle(stepVideo, "active");
            setStepStyle(stepAudio, "idle");
            setStepStyle(stepMerge, "idle");
          } else if (task.stage === "audio") {
            setStepStyle(stepVideo, "done");
            setStepStyle(stepAudio, "active");
            setStepStyle(stepMerge, "idle");
          } else if (task.stage === "merge") {
            setStepStyle(stepVideo, "done");
            setStepStyle(stepAudio, "done");
            setStepStyle(stepMerge, "active");
          } else if (task.stage === "done") {
            setStepStyle(stepVideo, "done");
            setStepStyle(stepAudio, "done");
            setStepStyle(stepMerge, "done");
            stageSpinner.classList.add("hidden");
            lastOutputFile = task.output_file || "";
            resultText.innerHTML =
              "<strong>Загрузка завершена!</strong><br/>Файл сохранен: <code class='break-all'>" +
              escapeHtml(lastOutputFile) +
              "</code>";
            resultBox.classList.remove("hidden");
            clearInterval(pollTimer);
            downloadBtn.disabled = false;
            analyzeBtn.disabled = false;
          } else if (task.stage === "error") {
            setStepStyle(stepVideo, "idle");
            setStepStyle(stepAudio, "idle");
            setStepStyle(stepMerge, "idle");
            stageSpinner.classList.add("hidden");
            showError(task.stage_text || "Ошибка загрузки");
            clearInterval(pollTimer);
            downloadBtn.disabled = false;
            analyzeBtn.disabled = false;
          }
        } catch (e) {
          console.error(e);
        }
      }

      function resetForNext() {
        if (urlInput) urlInput.value = "";
        lastAnalyzedUrl = "";
        lastOutputFile = "";
        if (analyzeError) analyzeError.classList.add("hidden");
        if (optionsSection) optionsSection.classList.add("hidden");
        if (progressSection) progressSection.classList.add("hidden");
        if (resultBox) resultBox.classList.add("hidden");
        if (urlInput) urlInput.focus();
      }

      function bindUi() {
        if (urlInput) {
          urlInput.addEventListener("paste", () => {
            setTimeout(() => {
              const val = urlInput.value.trim();
              if (val && val !== lastAnalyzedUrl && (val.includes("youtube.com") || val.includes("youtu.be"))) {
                analyzeUrl();
              }
            }, 120);
          });
          urlInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              analyzeUrl();
            }
          });
        }

        if (analyzeBtn) {
          analyzeBtn.addEventListener("click", (e) => {
            e.preventDefault();
            analyzeUrl();
          });
        }

        if (resultOpenFolderBtn) {
          resultOpenFolderBtn.addEventListener("click", () => openFolder(lastOutputFile));
        }
        if (resultNextBtn) {
          resultNextBtn.addEventListener("click", resetForNext);
        }
        if (downloadBtn) {
          downloadBtn.addEventListener("click", startDownload);
        }
      }

      if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", bindUi);
      } else {
        bindUi();
      }
      initStatus();
    })();
  </script>
</body>
</html>
"""


class AppHandler(BaseHTTPRequestHandler):
    """HTTP-обработчик для отдачи интерфейса и API-запросов."""

    def _send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def log_message(self, format, *args):
        return

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/api/status":
            self._send_json(check_dependencies())
        elif parsed.path == "/api/task":
            qs = urllib.parse.parse_qs(parsed.query)
            task_id = (qs.get("id") or [""])[0]
            with TASKS_LOCK:
                task = TASKS.get(task_id)
            if not task:
                self._send_json({"error": "Задача не найдена"}, status=404)
            else:
                self._send_json(task)
        else:
            self.send_error(404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/probe":
            try:
                data = self._read_json()
                url = (data.get("url") or "").strip()
                if not url:
                    self._send_json({"error": "Укажите ссылку на видео"}, status=400)
                    return
                info = probe_video_info(url)
                self._send_json(info)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)
        elif parsed.path == "/api/download":
            try:
                data = self._read_json()
                url = (data.get("url") or "").strip()
                lang = (data.get("lang") or "auto").strip()
                max_height = (data.get("max_height") or "best").strip()
                if not url:
                    self._send_json({"error": "Укажите ссылку на видео"}, status=400)
                    return

                task_id = str(uuid.uuid4())
                with TASKS_LOCK:
                    TASKS[task_id] = {
                        "id": task_id,
                        "status": "queued",
                        "stage": "video",
                        "stage_text": "Запуск...",
                        "progress": 0,
                        "logs": [],
                        "output_file": "",
                    }

                t = threading.Thread(
                    target=run_download_worker,
                    args=(task_id, url, lang, max_height),
                    daemon=True,
                )
                t.start()
                self._send_json({"task_id": task_id})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)
        elif parsed.path == "/api/open-folder":
            try:
                data = self._read_json()
                open_folder_in_explorer((data.get("path") or str(DOWNLOAD_DIR)).strip())
                self._send_json({"ok": True})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)
        else:
            self.send_error(404)



def main():
    deps = check_dependencies()
    port = find_free_port(DEFAULT_PORT)
    url = f"http://{HOST}:{port}"
    print("=" * 55)
    print(f"Сервер запущен: {url}")
    print(f"Папка загрузок: {deps['download_dir']}")
    print(f"yt-dlp найден:  {'ДА' if deps['yt_dlp'] else 'НЕТ (установите через PowerShell)'}")
    print(f"ffmpeg найден:  {'ДА' if deps['ffmpeg'] else 'НЕТ (установите через PowerShell)'}")
    print(f"cookies.txt:    {'ПОДКЛЮЧЕН' if deps['cookies_loaded'] else 'не используется'}")
    print("Откройте адрес выше в браузере. Для выхода нажмите Ctrl+C.")
    print("=" * 55)

    server = ThreadingHTTPServer((HOST, port), AppHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
        server.server_close()


if __name__ == "__main__":
    main()