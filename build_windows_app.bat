@echo off
title Building YT-Downloader App for Windows 11

echo ========================================================
echo   Building YT-Downloader.exe for Windows 11
echo ========================================================
echo.

:: Check Python
python --version > nul 2>&1
if errorlevel 1 (
echo [ERROR] Python not found! Please install Python 3.10+ and add to PATH.
pause
exit /b 1
)

:: Check required source files
if not exist "yt_downloader_desktop.py" (
echo [ERROR] File yt_downloader_desktop.py not found in current folder!
pause
exit /b 1
)
if not exist "yt_downloader_app_v3.py" (
echo [ERROR] File yt_downloader_app_v3.py not found in current folder!
pause
exit /b 1
)

:: Install or upgrade PyInstaller
echo [1/3] Installing PyInstaller...
python -m pip install --upgrade pyinstaller

:: Clean previous build folders
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist "YT-Downloader.spec" del /f /q "YT-Downloader.spec"

:: Build single windowed EXE without console window
echo.
echo [2/3] Building YT-Downloader.exe...
python -m PyInstaller --noconfirm --onefile --windowed --name "YT-Downloader" yt_downloader_desktop.py

if errorlevel 1 (
echo.
echo [ERROR] Build failed! Check messages above.
pause
exit /b 1
)

:: Copy yt-dlp.exe, ffmpeg.exe and cookies.txt into dist folder
echo.
echo [3/3] Copying helper tools into dist folder...
if exist "yt-dlp.exe" copy /y "yt-dlp.exe" "dist" > nul
if exist "C:\Tools\yt-dlp.exe" copy /y "C:\Tools\yt-dlp.exe" "dist" > nul

if exist "ffmpeg.exe" copy /y "ffmpeg.exe" "dist" > nul
if exist "C:\Tools\ffmpeg.exe" copy /y "C:\Tools\ffmpeg.exe" "dist" > nul

if exist "cookies.txt" copy /y "cookies.txt" "dist" > nul

echo.
echo ========================================================
echo   SUCCESS! App created at: dist\YT-Downloader.exe
echo ========================================================
echo.
explorer "dist"
pause