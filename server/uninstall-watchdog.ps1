# Usuwa watchdog Versus. Nie zatrzymuje działającego serwera.
param([string]$TaskName = "VersusWatchdog")

$ErrorActionPreference = "Stop"
schtasks /Delete /TN $TaskName /F
if ($LASTEXITCODE -ne 0) {
    Write-Host "Zadanie '$TaskName' nie istnieje albo nie można go usunąć." -ForegroundColor Yellow
} else {
    Write-Host "Watchdog '$TaskName' usunięty." -ForegroundColor Green
}
