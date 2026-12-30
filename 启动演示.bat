@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
if exist "E://Pyth//.venv//Scripts//python.exe" set "PY=E://Pyth//.venv//Scripts//python.exe"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
echo 正在启动演示页面，请稍候（黑框不要关）...
"%PY%" -m streamlit run app.py --server.port 8501 --browser.gatherUsageStats false
pause
