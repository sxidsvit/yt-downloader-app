@echo off
chcp 65001 >nul
title YT-DLP + FFmpeg — Локальный сервер

:: Переходим в текущую директорию расположения .bat файла
cd /d "%~dp0"

:: Запускаем открытие браузера через 2 секунды
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8765"

:: Запускаем скрипт
python yt_downloader_app_v2.py
pause