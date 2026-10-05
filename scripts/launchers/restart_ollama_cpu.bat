@echo off
REM Force Ollama to use CPU only (avoid CUDA errors)
set OLLAMA_NUM_GPU=0
set CUDA_VISIBLE_DEVICES=-1

REM Kill existing Ollama
taskkill /F /IM ollama.exe >nul 2>&1

REM Start Ollama in CPU mode
echo Starting Ollama in CPU-only mode...
start /B ollama serve

timeout /t 5 /nobreak >nul

echo Testing models...
ollama run llama3 "test"

echo.
echo Ollama is now running in CPU mode (slower but stable)
pause
