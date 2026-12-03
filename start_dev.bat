@echo off
REM ============================================================
REM  敲敲救 · 本地开发服务器启动脚本（免 Docker）
REM
REM  用法：在本文件所在目录双击运行，或
REM        start_dev.bat
REM
REM  作用：启动 Flask 开发服务器，监听 5000 端口，供 Apifox 调试。
REM  数据：使用本地 SQLite 文件 instance\dev.db，不依赖 MySQL 容器。
REM ============================================================

cd /d "%~dp0"

if not exist ".venv" (
    echo [错误] 未找到虚拟环境 .venv
    echo 请先在当前目录执行：python -m venv .venv
    echo 然后执行：.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    pause
    exit /b 1
)

if not exist "instance" mkdir instance

REM 数据库地址：SQLite 本地文件。注意必须用正斜杠。
set DATABASE_URL=sqlite:///D:/knock-rescue/instance/dev.db
set FLASK_ENV=development

echo.
echo ============================================
echo   敲敲救 后端开发服务器
echo ============================================
echo   地址：http://127.0.0.1:5000
echo   健康检查：http://127.0.0.1:5000/health
echo   数据库：instance\dev.db ^(SQLite 本地文件^)
echo   停止服务：在此窗口按 Ctrl+C
echo.
echo   提示：首次使用请先建表
echo   .venv\Scripts\python.exe -m flask --app run init-db
echo.
echo ============================================
echo.

REM 首次运行自动建表（表已存在则跳过，不报错）
.venv\Scripts\python.exe -m flask --app run init-db 2>nul

echo 正在启动...
.venv\Scripts\python.exe run.py

pause
