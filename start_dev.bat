@echo off
REM ============================================================
REM  Knock-Rescue - local dev server launcher (no Docker needed)
REM
REM  Usage: double-click this file in its folder, or run:
REM          start_dev.bat
REM
REM  Starts the Flask dev server on port 5000 for Apifox testing.
REM  Data: local SQLite file instance\dev.db - no MySQL container.
REM
REM  NOTE: keep this file ASCII-only. CMD reads .bat files using the
REM  system ANSI code page (GBK on Chinese Windows); UTF-8 Chinese
REM  comments get garbled and each garbled line is then executed as a
REM  command, which breaks the script. Same reason reset_db.bat is
REM  pure English.
REM ============================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment .venv not found.
    echo Create it first:  python -m venv .venv
    echo Then install deps: .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    pause
    exit /b 1
)

if not exist "instance" mkdir instance

REM SQLite URL: use %~dp0 (this script's own folder) so the path works
REM wherever the repo was cloned. Never hardcode D:/knock-rescue.
REM SQLite URLs need forward slashes, so convert backslashes.
set "DB_FILE=%~dp0instance\dev.db"
for %%i in ("%DB_FILE%") do set "DB_FILE=%%~fi"
set "DB_FILE=%DB_FILE:\=/%"
set "DATABASE_URL=sqlite:///%DB_FILE%"
set FLASK_ENV=development

echo.
echo ============================================
echo   Knock-Rescue - local dev server
echo ============================================
echo   URL:      http://127.0.0.1:5000
echo   Health:   http://127.0.0.1:5000/health
echo   Database: instance\dev.db  (local SQLite file)
echo   Stop:     press Ctrl+C in this window
echo.
echo ============================================
echo.

REM Create tables on first run (no-op if they already exist).
.venv\Scripts\python.exe -m flask --app run init-db

if errorlevel 1 (
    echo.
    echo [ERROR] Failed to initialize the database. See the output above.
    pause
    exit /b 1
)

echo.
echo Starting server...
.venv\Scripts\python.exe run.py

pause
