@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Start-CV.ps1" -Config "%~dp0config\machine.json" %*
exit /b %errorlevel%
