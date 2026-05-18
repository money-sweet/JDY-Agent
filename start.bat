@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   JDY 智能营销 Agent 启动器
echo ==========================================

:: 先杀掉占用 5000 端口的 Python 进程（解决端口占用问题）
echo [1/3] 检查并释放 5000 端口...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5000') do (
    echo        发现占用进程 PID: %%a，正在终止...
    taskkill /F /PID %%a >nul 2>&1
)

:: 顺便清理其他可能残留的 python.exe（本项目相关）
echo [2/3] 清理残留 Python 进程...
taskkill /F /IM python.exe >nul 2>&1
taskkill /F /IM pythonw.exe >nul 2>&1

echo [3/3] 启动 Flask 服务...
echo.
echo   访问地址: http://127.0.0.1:5000
echo   按 Ctrl+C 停止服务
echo   ==========================================
echo.

python app.py

echo.
echo 服务已停止
echo.
pause
