@echo off
chcp 65001 >nul
"%~dp0cv_workbench\.venv\Scripts\python.exe" -B "%~dp0cv_machine\launch.py" test-ui %*
exit /b %errorlevel%
