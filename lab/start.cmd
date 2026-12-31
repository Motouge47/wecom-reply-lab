@echo off
setlocal
cd /d "%~dp0"
python -B -m unittest -q
if errorlevel 1 goto failed
python -B serve.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Local demo could not start. Check Python 3.10 or newer and available TCP port 8765.
pause
exit /b 1
