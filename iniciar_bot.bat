@echo off
cd /d "%~dp0"
echo Bot de Telegram corriendo. Deja esta ventana abierta.
venv\Scripts\python.exe main.py bot
if errorlevel 1 (
  echo.
  echo ALGO FALLO. Toma una captura de esta ventana y mandasela a Claude.
)
pause
