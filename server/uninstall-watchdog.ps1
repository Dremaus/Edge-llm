# Usuwa watchdog Edge LLM. Nie zatrzymuje działającego serwera.
param([string]$TaskName = "EdgeLLMWatchdog")

$ErrorActionPreference = "Stop"
schtasks /Delete /TN $TaskName /F
if ($LASTEXITCODE -ne 0) {
    Write-Host "Zadanie '$TaskName' nie istnieje albo nie można go usunąć." -ForegroundColor Yellow
} else {
    Write-Host "Watchdog '$TaskName' usunięty." -ForegroundColor Green
}
