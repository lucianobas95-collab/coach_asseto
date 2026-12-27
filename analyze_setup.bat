@echo off
cd /d "%~dp0" || exit /b 1
python analyze_setup.py
pause
