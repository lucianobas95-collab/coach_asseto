@echo off
cd /d C:\ACC_Coach
start "ACC Gravador" cmd /k python gravador_acc.py
start "ACC Coach Voz" cmd /k python coach_voz.py