@echo off
REM Validates the project virtual environment before launchers run.

cd /d "%~dp0\..\.."

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: .venv is missing or incomplete.
    echo Run setup to recreate .venv with Python 3.10 first.
    exit /b 1
)

.venv\Scripts\python.exe -c "import sys; print(sys.version)" >nul 2>nul
if errorlevel 1 (
    echo ERROR: .venv python is not runnable.
    exit /b 1
)

exit /b 0
