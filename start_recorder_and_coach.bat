@echo off
cd /d "%~dp0" || exit /b 1
start "ACC Gravador" cmd /k python record_telemetry.py
start "ACC Coach Voz" cmd /k python voice_coach.py
