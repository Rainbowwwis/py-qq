@echo off
REM ============================================================
REM  Knock-Rescue - Local database reset script
REM
REM  Deletes the local SQLite database file and rebuilds all
REM  tables from the Alembic migration scripts.
REM
REM  WARNING: removes ALL local data. Cannot be undone.
REM
REM  Usage: double-click this file, or run: reset_db.bat
REM ============================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment .venv not found. Run start_dev.bat first.
    pause
    exit /b 1
)

if not exist "instance" mkdir instance

echo.
echo ============================================
echo   Knock-Rescue - local database reset
echo   WARNING: all local data will be lost
echo.
echo ============================================

REM 1) remove the old SQLite file (alembic_version goes with it)
if exist "instance\dev.db" (
    del /q "instance\dev.db"
    echo [OK] Old database file removed.
) else (
    echo [SKIP] No database file found, nothing to remove.
)

REM 2) rebuild every table by applying the migration scripts
set DATABASE_URL=sqlite:///D:/knock-rescue/instance/dev.db
.venv\Scripts\python.exe -m flask --app run db upgrade

if errorlevel 1 (
    echo.
    echo [ERROR] Migration failed. Check the output above.
    pause
    exit /b 1
)

echo.
echo [OK] Done. All tables rebuilt. You can register accounts again.
echo.
pause
