@echo off
cd /d "%~dp0" || exit /b 1
start "" pythonw desktop_app.py
exit
