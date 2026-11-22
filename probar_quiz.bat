@echo off
REM Genera un video de QUIZ (3 preguntas) y abre la carpeta de resultados.
REM Opcional: probar_quiz.bat neon   (plantillas: classic, neon, bold)
cd /d "%~dp0"
set PLANTILLA=%1
if "%PLANTILLA%"=="" set PLANTILLA=classic
echo Generando quiz con la plantilla %PLANTILLA% (tarda unos minutos)...
venv\Scripts\python.exe main.py quiz --plantilla %PLANTILLA%
if errorlevel 1 (
  echo.
  echo ALGO FALLO. Toma una captura de esta ventana y mandasela a Claude.
  pause
  exit /b 1
)
explorer "output"
pause
