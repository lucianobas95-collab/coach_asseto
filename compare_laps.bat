@echo off
cd /d "%~dp0" || exit /b 1
python compare_laps.py
pause
