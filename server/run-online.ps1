# Uruchamia serwer Versus w trybie online (NVIDIA NIM).
# Przykład:
#   .\run-online.ps1
#   .\run-online.ps1 -Tunnel
#   .\run-online.ps1 -Port 8088 -DataDir .\.data
param(
    [int]$Port = 8088,
    [string]$DataDir = (Join-Path $PSScriptRoot ".data"),
    [switch]$Tunnel,
    [string]$PublicUrl = "https://dremauslab.pl/versus"
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$key = $env:NVIDIA_API_KEY
if (-not $key) {
    $keyFile = Join-Path $env:USERPROFILE "API nvidia.txt"
    if (Test-Path $keyFile) {
        $key = (Get-Content $keyFile -Raw).Trim()
    }
}
if (-not $key) {
    throw "Brak klucza NVIDIA. Ustaw NVIDIA_API_KEY albo zapisz klucz w $env:USERPROFILE\API nvidia.txt."
}

if (-not $env:GITHUB_TOKEN) {
    try {
        $ghToken = (& gh auth token 2>$null)
        if ($LASTEXITCODE -eq 0 -and $ghToken) {
            $env:GITHUB_TOKEN = $ghToken.Trim()
        }
    } catch {
        # GitHub jest opcjonalny; bez tokena działają publiczne repozytoria.
    }
}
if (-not $env:GITHUB_USER) { $env:GITHUB_USER = "Dremaus" }

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Tworzę środowisko Python (pierwsze uruchomienie)..."
    python -m venv (Join-Path $PSScriptRoot ".venv")
    & $python -m pip install --upgrade pip
    & $python -m pip install -e ".[dev]"
}

$DataDir = [System.IO.Path]::GetFullPath($DataDir)
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DataDir "files") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DataDir "sandbox") | Out-Null

$env:NVIDIA_API_KEY = $key.Trim()
$env:EDGE_PROVIDER = "nvidia"
$env:EDGE_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
$env:EDGE_ROUTER_MODEL = "nvidia/nemotron-3.5-bolt-e4b"
$env:EDGE_MAIN_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
$env:EDGE_ALT_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
$env:EDGE_VISION_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
$env:EDGE_CODE_MODEL = "poolside/laguna-xs-2.1"
$env:EDGE_CODE_MODEL_ENABLED = "1"
$env:EDGE_TOKENS_FILE = Join-Path $DataDir "tokens.json"
$env:EDGE_DB_FILE = Join-Path $DataDir "versus.db"
$env:EDGE_PAIRING_FILE = Join-Path $DataDir "pairing.json"
$env:EDGE_FILES_DIR = Join-Path $DataDir "files"
$env:EDGE_SANDBOX_DIR = Join-Path $DataDir "sandbox"
$env:EDGE_PUBLIC_URL = $PublicUrl
$env:EDGE_RATE_PER_MIN = "60"
$env:EDGE_RATE_BURST = "10"
$env:EDGE_TIMEOUT_S = "300"
$env:EDGE_MAX_BODY_BYTES = "8388608"
$env:EDGE_DEBUG = "0"

# Nie uruchamiaj drugiej kopii, jeśli usługa już odpowiada.
try {
    $existing = Invoke-RestMethod "http://127.0.0.1:$Port/ready" -TimeoutSec 2
    if ($existing.status) {
        Write-Host "Versus już działa na porcie $Port. Nic nie zmieniam." -ForegroundColor Yellow
        exit 0
    }
} catch {
    # port wolny albo stary proces bez /ready
}

Push-Location $PSScriptRoot
try {
    if (-not (Test-Path $env:EDGE_TOKENS_FILE)) {
        Write-Host ""
        Write-Host "Brak tokenów. Tworzę token dla przeglądarki/telefonu:" -ForegroundColor Cyan
        & $python -m app.security.tokens add "Web"
        Write-Host ""
    }

    if ($Tunnel) {
        Write-Host "Dodaję Tailscale Funnel: $PublicUrl -> http://127.0.0.1:$Port" -ForegroundColor Cyan
        & tailscale funnel --bg --https=443 --set-path=/versus "http://127.0.0.1:$Port"
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Nie udało się dodać ścieżki Funnel. Sprawdź: tailscale funnel status"
        }
    }

    Write-Host ""
    Write-Host "Versus online" -ForegroundColor Green
    Write-Host "  lokalnie: http://127.0.0.1:$Port/"
    if ($Tunnel) { Write-Host "  publicznie: $PublicUrl/" }
    Write-Host "  dane: $DataDir"
    Write-Host "  zatrzymanie: Ctrl+C"
    Write-Host ""

    & $python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port $Port --no-access-log
}
finally {
    Pop-Location
}
