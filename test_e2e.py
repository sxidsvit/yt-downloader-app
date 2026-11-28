#!/usr/bin/env python3
"""
Конкретный E2E-тест для yt_downloader_app_v3.py под пользовательский сценарий:
1. Вставка URL в поле ввода (проверка автозапуска считывания).
2. Проверка успешного получения метаданных видео.
3. Выбор русского языка аудиодорожки и качества видео.
4. Запуск скачивания, склейки FFmpeg и проверка готового MP4-файла.
"""

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ARTIFACTS_DIR = Path("test_artifacts")
ARTIFACTS_DIR.mkdir(exist_ok=True)

SERVER_LOG = ARTIFACTS_DIR / "server.log"
CONSOLE_LOG = ARTIFACTS_DIR / "browser_console.log"
APP_URL = "http://127.0.0.1:8765"


# =====================================================================
# НАСТРОЙКИ ТЕСТА (задай здесь свою ссылку и нужные параметры)
# =====================================================================
TEST_VIDEO_URL = "https://www.youtube.com/watch?v=7I8B7CQky0Y"
TARGET_LANG = "ru"      # Нужный язык аудиодорожки (русский)
TARGET_RES = "1080"     # Нужное разрешение видео (1080p)
# =====================================================================


def wait_for_server(url: str, timeout: float = 15.0) -> bool:
    """Ожидает готовности HTTP-сервера приложения."""
    start = time.time()
    while time.time() - start < timeout:
        try:
            with urllib.request.urlopen(f"{url}/api/status", timeout=1) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    print("Запуск фонового сервера yt_downloader_app_v3.py...")
    server_log_file = open(SERVER_LOG, "w", encoding="utf-8")
    server_proc = subprocess.Popen(
        [sys.executable, "yt_downloader_app_v3.py"],
        stdout=server_log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )

    console_messages = []
    page_errors = []
    browser = None
    context = None

    try:
        if not wait_for_server(APP_URL):
            raise RuntimeError("Сервер приложения не запустился за 15 секунд! См. server.log")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            # Включаем запись видео всего прохождения теста в папку test_artifacts/videos
            context = browser.new_context(
                viewport={"width": 1280, "height": 950},
                record_video_dir=str(ARTIFACTS_DIR / "videos"),
                record_video_size={"width": 1280, "height": 950},
            )
            page = context.new_page()

            page.on("console", lambda msg: console_messages.append(f"[{msg.type.upper()}] {msg.text}"))
            page.on("pageerror", lambda err: page_errors.append(f"[PAGE_ERROR] {err}"))

            # ШАГ 1: Открываем страницу и имитируем вставку URL (paste) в инпут
            print(f"1. Открываем {APP_URL} и вставляем ссылку: {TEST_VIDEO_URL}")
            page.goto(APP_URL, wait_until="networkidle")

            url_input = page.locator("#urlInput")
            url_input.focus()
            # Вставляем значение и генерируем событие paste (как при Ctrl+V),
            # чтобы проверить автоматический запуск анализа без клика по кнопке
            page.evaluate(
                """(url) => {
                    const el = document.getElementById('urlInput');
                    el.value = url;
                    el.dispatchEvent(new Event('paste', { bubbles: true }));
                }""",
                TEST_VIDEO_URL,
            )

            # ШАГ 2: Проверяем, что считывание запустилось автоматически и завершилось
            print("2. Ожидаем автоматического считывания метаданных видео...")
            page.wait_for_selector("#optionsSection:not(.hidden), #analyzeError:not(.hidden)", timeout=45000)
            page.wait_for_timeout(400)
            page.screenshot(path=str(ARTIFACTS_DIR / "01_after_paste_probe.png"), full_page=True)

            if page.locator("#analyzeError").is_visible():
                err_text = page.locator("#analyzeError").inner_text()
                raise RuntimeError(f"Ошибка при считывании видео: {err_text}")

            video_title = page.locator("#videoTitle").inner_text().strip()
            print(f"   Видео успешно считано: '{video_title}'")
            assert len(video_title) > 0, "Заголовок видео пустой!"

            # ШАГ 3: Выбираем русский язык из выпадающего списка
            print(f"3. Выбираем язык аудиодорожки: {TARGET_LANG}")
            lang_options = page.locator("#langSelect option").evaluate_all(
                "opts => opts.map(o => ({ value: o.value, text: o.textContent }))"
            )
            print(f"   Доступные языки: {lang_options}")

            # Ищем точный код 'ru' или вариант вроде 'ru-RU'
            ru_option = next(
                (o["value"] for o in lang_options if o["value"] == TARGET_LANG or o["value"].startswith(f"{TARGET_LANG}-")),
                None,
            )
            assert ru_option is not None, f"Русский язык ({TARGET_LANG}) не найден в списке доступных дорожек: {lang_options}"
            page.select_option("#langSelect", ru_option)

            # ШАГ 4: Выбираем качество изображения (1080p)
            res_options = page.locator("#resSelect option").evaluate_all(
                "opts => opts.map(o => ({ value: o.value, text: o.textContent }))"
            )
            print(f"4. Доступные разрешения: {res_options}")
            available_res_values = [o["value"] for o in res_options]
            assert TARGET_RES in available_res_values, (
                f"Разрешение {TARGET_RES}p не найдено в списке доступных: {res_options}"
            )
            print(f"   Выбираем качество: {TARGET_RES}p")
            page.select_option("#resSelect", TARGET_RES)
            page.screenshot(path=str(ARTIFACTS_DIR / "02_options_selected.png"), full_page=True)

            # ШАГ 5: Запускаем скачивание и склейку FFmpeg
            print("5. Нажимаем кнопку 'Скачать и объединить в MP4'...")
            page.click("#downloadBtn")

            # Ждем появления блока результата или блока ошибки (даем до 3 минут на скачивание и склейку)
            page.wait_for_selector("#resultBox:not(.hidden), #analyzeError:not(.hidden)", timeout=180000)
            page.wait_for_timeout(500)
            page.screenshot(path=str(ARTIFACTS_DIR / "03_download_result.png"), full_page=True)

            if page.locator("#analyzeError").is_visible():
                err_text = page.locator("#analyzeError").inner_text()
                raise RuntimeError(f"Ошибка при скачивании/склейке: {err_text}")

            result_text = page.locator("#resultText").inner_text()
            print(f"   Результат в UI: {result_text}")
            assert "Загрузка завершена!" in result_text, "Не появилось сообщение об успешной загрузке!"

            # Проверяем, что в папке загрузок реально появился непустой MP4-файл
            download_dir = Path.home() / "Downloads" / "YT-DLP-UI"
            mp4_files = list(download_dir.glob("*.mp4"))
            assert len(mp4_files) > 0, f"MP4-файл не найден в папке {download_dir}"
            file_size = mp4_files[0].stat().st_size
            print(f"   Файл создан: {mp4_files[0].name} ({file_size} байт)")
            assert file_size > 10000, "Скачанный MP4-файл подозрительно маленький или пустой!"

            # ШАГ 6: Проверяем отсутствие ошибок JavaScript
            assert len(page_errors) == 0, f"Обнаружены JS-ошибки на странице: {page_errors}"
            print("ВСЕ ШАГИ СЦЕНАРИЯ УСПЕШНО ПРОЙДЕНЫ!")

            # Закрываем контекст до выхода из блока with, чтобы Playwright финализировал видеофайл
            context.close()
            context = None
            browser.close()
            browser = None

    finally:
        # Гарантированно сохраняем видео, даже если тест упал с ошибкой на середине
        if context is not None:
            try:
                context.close()
            except Exception:
                pass
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass

        with open(CONSOLE_LOG, "w", encoding="utf-8") as f:
            f.write("=== PAGE ERRORS ===\n")
            f.write("\n".join(page_errors) + "\n\n")
            f.write("=== CONSOLE LOGS ===\n")
            f.write("\n".join(console_messages) + "\n")

        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_proc.kill()
        server_log_file.close()


if __name__ == "__main__":
    main()