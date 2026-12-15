@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
"%~dp0cv_workbench\.venv\Scripts\python.exe" -B "%~dp0cv_machine\launch.py" agent --window %*
set "pi_exit=%errorlevel%"
if not "%pi_exit%"=="0" pause
exit /b %pi_exit%
