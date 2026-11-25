# Instalador de MastaMind (ai_studio_en) para Windows
# Uso: clic derecho en este archivo -> "Ejecutar con PowerShell"
$ErrorActionPreference = "Stop"
$Repo   = "https://github.com/Angel0Master/Studio-AI.git"
$Branch = "claude/cool-planck-iv7i98"
$Dest   = Join-Path $env:USERPROFILE "Studio-AI"

function Paso($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Yellow }
function Recargar-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
}
function Instalar($id, $nombre) {
    Write-Host "   - $nombre..."
    winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements | Out-Null
}

try {
    Paso "1/5 Revisando winget (instalador de Windows)"
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "No encontre 'winget'. Instala 'App Installer' desde la Microsoft Store y vuelve a ejecutar este archivo."
    }

    Paso "2/5 Instalando programas (Python 3.12, Git, FFmpeg, eSpeak NG). Puede tardar unos minutos"
    Instalar "Python.Python.3.12" "Python 3.12"
    Instalar "Git.Git" "Git"
    Instalar "Gyan.FFmpeg" "FFmpeg"
    try { Instalar "eSpeak-NG.eSpeak-NG" "eSpeak NG" } catch { Write-Host "   (eSpeak NG no se pudo instalar; Kokoro trae su propia copia)" }
    Recargar-Path

    Paso "3/5 Descargando el proyecto en $Dest"
    if (Test-Path (Join-Path $Dest ".git")) {
        git -C $Dest fetch origin $Branch
        git -C $Dest checkout $Branch
        git -C $Dest pull origin $Branch
    } else {
        Write-Host "   Si se abre una ventana de GitHub, inicia sesion con tu cuenta."
        git clone -b $Branch $Repo $Dest
        if ($LASTEXITCODE -ne 0) { throw "No se pudo descargar el proyecto desde GitHub." }
    }
    Set-Location $Dest

    Paso "4/5 Preparando Python e instalando librerias (descarga grande, 10-20 min la primera vez)"
    if (-not (Test-Path "venv")) { py -3.12 -m venv venv }
    & .\venv\Scripts\python.exe -m pip install --upgrade pip
    & .\venv\Scripts\python.exe -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "No se pudieron instalar las librerias de Python (pip)." }
    & .\venv\Scripts\python.exe -m playwright install chromium   # navegador para los estilos web (dashboard...)

    Paso "Extra: Blender (3D con tu tarjeta grafica, gratis)"
    try { Instalar "BlenderFoundation.Blender" "Blender" } catch { Write-Host "   (Blender no se pudo instalar; se puede bajar de blender.org)" }

    Paso "Extra: Claude Code (escribe los guiones con tu Claude Pro)"
    if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
        try { Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression; Recargar-Path }
        catch { Write-Host "   (No se pudo instalar Claude Code; ver docs\piloto_automatico.md)" }
    }
    Write-Host "   Luego escribe 'claude' en PowerShell una vez para iniciar sesion con tu cuenta."

    Paso "5/5 Archivo de claves (.env)"
    if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
    Write-Host ""
    Write-Host "LISTO. Se abrira el archivo .env en el Bloc de notas." -ForegroundColor Green
    Write-Host "Pega tu clave despues de PIXABAY_API_KEY=  , guarda (Ctrl+S) y cierra."
    Write-Host "Despues, para probar, da doble clic en 'probar_demo.bat' dentro de $Dest"
    Start-Process notepad.exe (Join-Path $Dest ".env") -Wait
    explorer.exe $Dest
}
catch {
    Write-Host ""
    Write-Host "ALGO FALLO: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Toma una captura de esta ventana y mandasela a Claude."
}
Write-Host ""
Read-Host "Presiona Enter para cerrar"
