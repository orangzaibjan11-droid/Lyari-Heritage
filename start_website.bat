@echo off
cd /d "%~dp0"
echo Starting LYARI HERITAGE Digital Archive...
echo Opening http://127.0.0.1:5050 in your browser...
start "" http://127.0.0.1:5050
.\.venv\Scripts\python.exe app.py
pause
