# Usuwa autostart Versus z HKCU. Nie zatrzymuje działającego serwera.
param([string]$Name = "VersusOnline")

$ErrorActionPreference = "Stop"
$runKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
try {
    Remove-ItemProperty -Path $runKey -Name $Name -ErrorAction Stop
    Write-Host "Autostart '$Name' usunięty." -ForegroundColor Green
} catch {
    Write-Host "Wpis '$Name' nie istnieje." -ForegroundColor Yellow
}
