@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY_EXE=python"
where python >nul 2>&1 || if exist "D:\anaconda3\python.exe" set "PY_EXE=D:\anaconda3\python.exe"
echo 正在启动航空发动机钣金双智能体可执行 Demo (http://127.0.0.1:5050) ...
start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:5050"
"%PY_EXE%" app.py
pause
