# Rejestruje Edge LLM w autostarcie użytkownika (HKCU\...\Run).
# Nie wymaga administratora i nie tworzy zadania systemowego.
param(
    [int]$Port = 8088,
    [string]$Name = "EdgeLLMOnline"
)

$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "run-online.ps1"
if (-not (Test-Path $script)) {
    throw "Brak pliku $script"
}

$command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`" -Port $Port -Tunnel"
$runKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
New-Item -Path $runKey -Force | Out-Null
New-ItemProperty -Path $runKey -Name $Name -Value $command -PropertyType String -Force | Out-Null

Write-Host ""
Write-Host "Autostart '$Name' zapisany w HKCU." -ForegroundColor Green
Write-Host "  start: przy logowaniu użytkownika"
Write-Host "  skrypt: $script -Port $Port -Tunnel"
Write-Host ""
Write-Host "Sprawdź: Get-ItemProperty '$runKey' -Name $Name"
Write-Host ('Usuń: ' + (Join-Path $PSScriptRoot 'uninstall-autostart.ps1') + ' -Name ' + $Name)
