@echo off
REM Health check for Daniel AI on Windows
cd /d "%~dp0\..\.."

call .venv\Scripts\activate.bat

@echo off
powershell -Command "try { Invoke-RestMethod -Uri 'http://localhost:5000/api/health' -TimeoutSec 5 | Out-Null; Write-Output 'OK' } catch { Write-Output 'FAILED'; exit 2 }"
