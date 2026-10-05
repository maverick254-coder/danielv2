@echo off
REM === Daniel AI Full Stack Launcher ===
REM Starts Flask API (with orchestrator) + Vite frontend together

REM Move to project root
cd /d "%~dp0\..\.."

call scripts\launchers\preflight_venv.bat
if errorlevel 1 exit /b 1

REM Activate Python virtual environment
call .venv\Scripts\activate.bat

REM Start Ollama engine (LLM service) in new window
start "Ollama Engine" cmd /k "ollama serve"

REM Start Whisper/TTS server (port 5001) in new window
start "Daniel Whisper" cmd /k "python -m input_output.whisper_server"

REM Start API server (Flask) in new window
start "Daniel API" cmd /k "python -m backend.runtime_layer.api_server"

REM Small delay to let API bind
timeout /t 2 /nobreak >nul

REM Start frontend (Vite) in new window
cd ui\client
start "Daniel UI" cmd /k "npm run dev"

REM Return to root
cd /d "%~dp0\..\.."

echo Launched API (port 5000) and UI (port 3090). Close windows to stop.
