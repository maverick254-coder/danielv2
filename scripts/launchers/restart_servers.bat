@echo off
echo Stopping existing servers...
taskkill /F /IM python.exe /FI "WINDOWTITLE eq api_server*" 2>nul
taskkill /F /IM python.exe /FI "WINDOWTITLE eq whisper_server*" 2>nul
timeout /t 2 /nobreak >nul

echo Starting API Server...
start "api_server" /MIN python -m backend.runtime_layer.api_server

timeout /t 3 /nobreak >nul

echo Starting Whisper/TTS Server...
start "whisper_server" /MIN python -m input_output.whisper_server

timeout /t 2 /nobreak >nul
echo.
echo Servers started!
echo API Server: http://localhost:5000
echo Whisper Server: http://localhost:5001
echo.
pause
