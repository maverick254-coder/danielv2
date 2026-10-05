@echo off
REM Daniel AI Web Server Launcher (Windows)

cd /d "%~dp0\..\.."

call scripts\launchers\preflight_venv.bat
if errorlevel 1 exit /b 1

REM Activate virtual environment
call .venv\Scripts\activate.bat

REM Install requirements
echo Installing dependencies...
pip install flask flask-cors -q

REM Start backend server in new window
echo.
echo 🚀 Starting Daniel AI System...
echo 📺 Frontend: http://localhost:5173
echo 📡 Backend API: http://localhost:5000
echo.

start "Daniel AI - Backend" cmd /k "call .venv\Scripts\activate.bat && python -m backend.runtime_layer.api_server"

REM Wait a moment for backend to initialize
timeout /t 3 /nobreak >nul

REM Start frontend in new window
cd ui\client
if not exist "node_modules" (
    echo Installing frontend dependencies...
    call npm install
)

start "Daniel AI - Frontend" cmd /k "npm run dev"

echo.
echo ✅ Both servers started!
echo 📺 Open browser: http://localhost:3090
echo.
