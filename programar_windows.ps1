# Programa el piloto automatico de MastaMind en el Programador de tareas de Windows.
# Uso: clic derecho -> "Ejecutar con PowerShell" (una sola vez).
$ErrorActionPreference = "Stop"
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py  = Join-Path $Dir "venv\Scripts\python.exe"
$Main = Join-Path $Dir "main.py"

$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -DontStopIfGoingOnBatteries `
            -AllowStartIfOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 12)

# 1) Ciclo semanal: domingo 9:00
$a1 = New-ScheduledTaskAction -Execute $Py -Argument "`"$Main`" ciclo" -WorkingDirectory $Dir
$t1 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 9:00am
Register-ScheduledTask -TaskName "MastaMind - Ciclo semanal" -Action $a1 -Trigger $t1 -Settings $settings -Force | Out-Null

# 2) Ciclo diario (clips de campanas, pedidos /nuevo, rehacer): todos los dias 8:30
$a2 = New-ScheduledTaskAction -Execute $Py -Argument "`"$Main`" ciclo --diario" -WorkingDirectory $Dir
$t2 = New-ScheduledTaskTrigger -Daily -At 8:30am
Register-ScheduledTask -TaskName "MastaMind - Ciclo diario" -Action $a2 -Trigger $t2 -Settings $settings -Force | Out-Null

# 3) Bot de Telegram: arranca al iniciar sesion
$a3 = New-ScheduledTaskAction -Execute $Py -Argument "`"$Main`" bot" -WorkingDirectory $Dir
$t3 = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
Register-ScheduledTask -TaskName "MastaMind - Bot" -Action $a3 -Trigger $t3 -Settings $settings -Force | Out-Null

# Permitir que la PC se despierte para tareas programadas (plan de energia actual)
powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_SLEEP RTCWAKE 1 | Out-Null
powercfg /SETACTIVE SCHEME_CURRENT | Out-Null

Write-Host ""
Write-Host "LISTO. Tareas creadas:" -ForegroundColor Green
Write-Host " - MastaMind - Ciclo semanal (domingo 9:00)"
Write-Host " - MastaMind - Ciclo diario (8:30)"
Write-Host " - MastaMind - Bot (al iniciar sesion)"
Write-Host "Puedes verlas en 'Programador de tareas' de Windows."
Start-ScheduledTask -TaskName "MastaMind - Bot"
Read-Host "Presiona Enter para cerrar"
