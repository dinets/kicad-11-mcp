@echo off
setlocal
cd /d "%~dp0"
py -3.13 -I install.py
if errorlevel 1 (
  echo Installation failed. Read the error above.
  pause
  exit /b 1
)
echo Local installation complete. See README.md for Codex setup.
pause
