@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
"%~dp0cv_workbench\.venv\Scripts\python.exe" -B "%~dp0cv_machine\launch.py" deploy %*
exit /b %errorlevel%
