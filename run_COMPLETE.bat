@echo off
set PYTHONUTF8=1
cd /d "%~dp0"
echo Starting MMB main_COMPLETE.py ...
python main_COMPLETE.py %*
if errorlevel 1 pause
