@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if "%~1"=="auto" goto autonomous
"%~dp0cv_workbench\.venv\Scripts\python.exe" -B "%~dp0local_cv.py" %*
exit /b %errorlevel%
:autonomous
"%~dp0cv_workbench\.venv\Scripts\python.exe" -B "%~dp0cv_agent_tests\guarded\auto.py" %*
exit /b %errorlevel%
