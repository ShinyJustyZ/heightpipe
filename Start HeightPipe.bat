@echo off
setlocal
cd /d "%~dp0"

set "PYW=%~dp0.venv\Scripts\pythonw.exe"
if exist "%PYW%" (
    start "" "%PYW%" -m heightpipe
    exit /b 0
)

set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%PY%" (
    "%PY%" -m heightpipe
    if errorlevel 1 pause
    exit /b %errorlevel%
)

echo.
echo [HeightPipe] The Python environment is not set up yet.
echo Double-click "Setup Windows.bat" once, then double-click this file again.
echo See QUICKSTART.md for details.
echo.
pause
exit /b 1
