@echo off
REM Зупинка середовища розробки: бекенд (порт 8000), фронтенд (порт 5173), потім бази.
REM Вікна бекенду/фронтенду — вкладки Windows Terminal, тож за заголовком вікна їх не знайти:
REM taskkill за заголовком вбив би весь Windows Terminal. Тому зупиняємо процеси, що слухають порти.
chcp 65001 >nul
cd /d "%~dp0"

echo [1/3] Зупиняю бекенд (порт 8000)...
call :killport 8000

echo [2/3] Зупиняю фронтенд (порт 5173)...
call :killport 5173

echo [3/3] Зупиняю бази (PostgreSQL + Qdrant)...
docker compose -f docker\compose.dev.yml stop
if errorlevel 1 (
    echo Попередження: не вдалося зупинити бази. Перевір, чи запущено Docker Desktop.
    exit /b 1
)

echo Готово.
exit /b 0

:killport
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":%1 .*LISTENING"') do (
    echo   зупиняю процес %%p
    taskkill /PID %%p /T /F >nul 2>&1
)
exit /b 0
