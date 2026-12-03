@echo off
REM ============================================================
REM  knock-rescue : approve rescuers
REM
REM  Sets rescuer_profile.verify_status to 'approved'.
REM  There is NO API for this field yet, but find_candidates() only
REM  returns 'approved' rescuers. Without this, dispatch is empty.
REM
REM  Usage: double-click, or run: approve_rescuer.bat
REM ============================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Run start_dev.bat first.
    pause
    exit /b 1
)

.venv\Scripts\python.exe approve_rescuer.py

echo.
pause
