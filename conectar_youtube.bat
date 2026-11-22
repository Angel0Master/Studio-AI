@echo off
cd /d "%~dp0"
echo Se abrira el navegador para conectar tu canal de YouTube.
venv\Scripts\python.exe main.py youtube-login
if errorlevel 1 (
  echo.
  echo ALGO FALLO. Toma una captura de esta ventana y mandasela a Claude.
)
pause
