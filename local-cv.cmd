@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
"%~dp0cv_workbench\.venv\Scripts\python.exe" -B "%~dp0local_cv.py" %*
exit /b %errorlevel%
