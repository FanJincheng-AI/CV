@echo off
chcp 65001 >nul
"%~dp0cv_workbench\.venv\Scripts\python.exe" -B "%~dp0cv_machine\launch.py" agent --window %*
if errorlevel 1 pause
