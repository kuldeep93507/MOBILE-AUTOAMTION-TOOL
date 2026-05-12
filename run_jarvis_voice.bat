@echo off
echo ========================================
echo MMB Jarvis - Voice Control Launcher
echo ========================================
echo.
echo Installing dependencies...
C:\Python313\python.exe -m pip install SpeechRecognition pyttsx3 -q

echo.
echo Starting JARVIS Voice Control...
echo Say "Jarvis" followed by command
echo Examples:
echo   - "Jarvis start automation"
echo   - "Jarvis scan devices"
echo   - "Jarvis home"
echo   - "Jarvis screenshot"
echo.
echo Press Ctrl+C to stop
echo ========================================
echo.

C:\Python313\python.exe jarvis_voice.py

pause
