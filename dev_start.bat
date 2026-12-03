@echo off
REM Перший запуск (одноразово): python -m rulesapp.prepare_pilot  (міграції, засів, 5 ігор пілоту)
REM Запуск середовища розробки: бази (PostgreSQL + Qdrant), бекенд (порт 8000), фронтенд (порт 5173).
REM Бекенд і фронтенд відкриваються у двох окремих вікнах; логи пишуться у runs\dev\.
REM .env не чіпаємо. RULESAPP_LLM береться з .env або середовища (за замовчуванням real).
REM Для розробки без LLM перед запуском: set RULESAPP_LLM=fake
chcp 65001 >nul
cd /d "%~dp0"

echo [1/4] Запускаю бази (PostgreSQL + Qdrant)...
docker compose -f docker\compose.dev.yml up -d --wait
if errorlevel 1 (
    echo Помилка: бази не стали healthy. Перевір, чи запущено Docker Desktop.
    exit /b 1
)

echo [2/4] Стан контейнерів:
docker compose -f docker\compose.dev.yml ps

if not exist runs\dev mkdir runs\dev

echo [3/4] Запускаю бекенд у окремому вікні (логи: runs\dev\backend.log)...
start "rulesapp-backend" cmd /c "conda run -n rag --no-capture-output uvicorn rulesapp.main:app --port 8000 --app-dir app\backend >> runs\dev\backend.log 2>&1"

echo [4/4] Запускаю фронтенд у окремому вікні (логи: runs\dev\web.log)...
start "rulesapp-web" cmd /c "cd app\web && npm run dev >> ..\..\runs\dev\web.log 2>&1"

echo.
echo Готово. Почекай кілька секунд і відкрий:
echo   Фронтенд: http://localhost:5173
echo   Статус бекенду: http://localhost:8000/api/status
echo Зупинити все: dev_stop.bat
echo Для розробки без LLM: set RULESAPP_LLM=fake перед запуском dev_start.bat
exit /b 0
