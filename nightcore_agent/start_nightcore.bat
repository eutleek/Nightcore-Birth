@echo off
cd /d "%~dp0"
start "" "http://127.0.0.1:8765/"
"%~dp0..\.venv\Scripts\python.exe" "%~dp0server.py" 8765 --no-browser
pause
