@echo off
REM === Daniel AI Launcher ===

REM Go to project directory
cd /d "%~dp0\..\.."

call scripts\launchers\preflight_venv.bat
if errorlevel 1 exit /b 1

REM Activate Python virtual environment
call .venv\Scripts\activate.bat

REM Start Whisper server in a separate window (optional, only if using voice input)
start cmd /k "python -m input_output.whisper_server"

REM Add a small delay to ensure Whisper server is ready
timeout /t 2 /nobreak >nul

REM Start Daniel main program
python -m core.main

REM Keep window open after exit
pause
