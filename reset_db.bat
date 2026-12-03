@echo off
REM ============================================================
REM  敲敲救 · 本地数据库重置脚本
REM
REM  作用：清空本地 SQLite 数据库的所有表，用于反复调试时重置状态。
REM  警告：会删除所有本地数据，不可恢复。
REM
REM  用法：双击运行，或 reset_db.bat
REM ============================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [错误] 未找到虚拟环境 .venv，请先运行 start_dev.bat
    pause
    exit /b 1
)

echo.
echo ============================================
echo   敲敲救 本地数据库重置
echo ============================================
echo   警告：将清空所有本地数据
echo.
echo ============================================

.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('instance/dev.db'); [c.execute('DELETE FROM '+t) for t in ['user','notification_log','dispatch_record','help_order','rescuer_profile']]; c.commit(); print('已清空：user / help_order / dispatch_record / notification_log / rescuer_profile')"

echo.
echo 完成，现在可以重新注册了。
echo.
pause
