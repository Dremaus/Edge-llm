# Instaluje watchdog: co 5 minut sprawdza, czy Edge LLM działa, i w razie potrzeby
# uruchamia start-edge.cmd. run-online.ps1 sam wykrywa żywy /ready i nie tworzy
# drugiej kopii. Nie wymaga administratora.
param(
    [string]$TaskName = "EdgeLLMWatchdog",
    [int]$Minutes = 5
)

$ErrorActionPreference = "Stop"
$cmd = Join-Path $PSScriptRoot "start-edge.cmd"
if (-not (Test-Path $cmd)) {
    throw "Brak pliku $cmd"
}
if ($Minutes -lt 1 -or $Minutes -gt 60) {
    throw "Minutes musi być od 1 do 60."
}

schtasks /Create /SC MINUTE /MO $Minutes /TN $TaskName /TR "`"$cmd`"" /F
if ($LASTEXITCODE -ne 0) {
    throw "Nie udało się utworzyć zadania $TaskName."
}

Write-Host ""
Write-Host "Watchdog '$TaskName' utworzony (co $Minutes min)." -ForegroundColor Green
Write-Host "Sprawdź: schtasks /Query /TN $TaskName /V /FO LIST"
Write-Host ('Usuń: ' + (Join-Path $PSScriptRoot 'uninstall-watchdog.ps1') + ' -TaskName ' + $TaskName)
