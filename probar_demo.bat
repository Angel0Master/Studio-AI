@echo off
REM Prueba de MastaMind: genera el video de demostracion y abre la carpeta.
cd /d "%~dp0"
echo Generando video de prueba (la primera vez descarga la voz, ~330 MB)...
venv\Scripts\python.exe main.py demo
if errorlevel 1 (
  echo.
  echo ALGO FALLO. Toma una captura de esta ventana y mandasela a Claude.
  pause
  exit /b 1
)
explorer "output\demo_fase1_bold_pop"
pause
