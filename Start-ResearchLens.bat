@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv || goto error
)
if not exist ".venv\lens-installed" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto error
    echo installed > ".venv\lens-installed"
)
echo Open http://127.0.0.1:8765 in your browser after the server starts.
".venv\Scripts\python.exe" app.py || goto error
exit /b 0
:error
echo Check that Python 3.12 with the Windows Python launcher is installed.
pause
exit /b 1
