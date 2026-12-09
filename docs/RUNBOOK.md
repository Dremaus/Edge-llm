# Runbook: Versus Online

**Owner:** Witek / Dremaus | **Frequency:** as needed, plus after reboot
**Last updated:** 2026-12-07 | **Last run:** 2026-12-07 00:40

## Purpose

Keep the public Versus endpoint, NVIDIA NIM routing and the Android APK usable.
Use this when the server is down, the pairing code expired, a model changed, or the
APK must be rebuilt.

## Prerequisites

- [ ] Windows account `witek` logged in, PowerShell available.
- [ ] `C:\Users\witek\API nvidia.txt` contains a valid NVIDIA key (not in repo).
- [ ] Python venv exists at `C:\Users\witek\Versus\server\.venv`.
- [ ] Tailscale is logged in and Funnel is allowed for the node.
- [ ] Android SDK at `%LOCALAPPDATA%\Android\Sdk`, Java 17, Gradle 8.7 or wrapper.
- [ ] The laptop must stay awake and online for the public URL to work.

## Procedure

### 1. Start or verify the server

```powershell
cd C:\Users\witek\Versus\server
$env:NVIDIA_API_KEY = (Get-Content "$env:USERPROFILE\API nvidia.txt" -Raw).Trim()
.\run-online.ps1 -Port 8088
```

**Expected:** `Versus online`, `lokalnie: http://127.0.0.1:8088/`.
**If it fails:** check `Get-NetTCPConnection -LocalPort 8088`; stop the stale process
with `taskkill /PID <pid> /T /F`, then retry.

Ręczny start w tle (bez okna):

```powershell
.\start-edge.cmd
```

With public Funnel:

```powershell
.\run-online.ps1 -Port 8088 -Tunnel
```

**Expected:** `https://dremauslab.pl/versus/` returns the UI.
**If it fails:** `tailscale funnel status`; re-add with
`tailscale funnel --bg --https=443 --set-path=/versus http://127.0.0.1:8088`.

The script refuses to start a second copy: it calls `/ready` first and exits 0 if
the service is already alive.

### 2. Check health

```powershell
Invoke-RestMethod http://127.0.0.1:8088/ready | ConvertTo-Json -Depth 5
```

**Expected:** `status=ok`, `provider=nvidia`, `configured=true`, roles for
router/main/alt/vision/code.

```powershell
curl.exe -N http://127.0.0.1:8088/v1/chat/completions `
  -H "Authorization: Bearer <token>" `
  -H "Content-Type: application/json" `
  -d '{"model":"auto","stream":true,"messages":[{"role":"user","content":"Cześć"}]}'
```

**Expected:** `data: {...}` chunks and `[DONE]`.

### 3. Pair a phone or browser

```powershell
$env:EDGE_TOKENS_FILE="$PWD\.data\tokens.json"
$env:EDGE_PAIRING_FILE="$PWD\.data\pairing.json"
$env:EDGE_PUBLIC_URL="https://dremauslab.pl/versus"
.\.venv\Scripts\python -m app.security.pairing new
```

**Expected:** `Kod parowania: XXXX-XXXX-XX`, valid 10 minutes.
Use it in the APK or at the web pairing screen. A code is single-use.

Long-lived token:

```powershell
.\.venv\Scripts\python -m app.security.tokens add "Telefon"
```

CLI writes the token to a new 0600 file (default `token-<id>.txt` next to the
tokens file) and prints only the path. Pass the token to the operator, then
delete the file. Expected: `token: /.../token-<id>.txt (0600)`.

Revoke:

```powershell
.\.venv\Scripts\python -m app.security.tokens list
.\.venv\Scripts\python -m app.security.tokens revoke <id>
```

### 3a. Repozytoria GitHub tylko dla właściciela

Domyślnie żadne urządzenie nie ma zakresu `repos`. Na Acerze:

```bash
docker exec -it versus python -m app.security.tokens list
docker exec -it versus python -m app.security.tokens grant <device-id> repos
docker exec -it versus python -m app.security.tokens revoke-scope <device-id> repos
```

Nowy telefon właściciela można sparować od razu z dostępem:

```bash
docker exec -it versus python -m app.security.pairing new --repos
```

`list` pokazuje id, nazwę, rodzaj, źródło, zakresy oraz pełny czas utworzenia
ze strefą (`YYYY-MM-DD HH:MM UTC±HH:MM`); nigdy hash ani token. Stare wpisy
bez pola `source` pokazują `?`. Parowanie zapisuje w logu linię audytu
`token-audit event=redeem id=… device="…" scopes=… source=pairing` — bez kodu,
tokenu i hasha.
Bez zakresu `/v1/github/*` zwraca 403 `repos_forbidden`, a UI ukrywa
„Repozytoria”. Tokeny usługowe pozostają bez dostępu. Rollback: `git revert`
commita; stare `tokens.json` bez `scopes` działa dalej (pusta lista).

### 4. Install autostart (current user)

```powershell
cd C:\Users\witek\Versus\server
.\install-autostart.ps1 -Port 8088
```

**Expected:** `Autostart 'VersusOnline' zapisany w HKCU.` It uses
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, so no admin is required.
The server starts at the next user logon.

Remove:

```powershell
.\uninstall-autostart.ps1
```

Watchdog (co 5 minut, opcjonalnie):

```powershell
.\install-watchdog.ps1 -Minutes 5
.\uninstall-watchdog.ps1
```

**Expected:** task `VersusWatchdog` w Harmonogramie; jeśli `/ready` żyje,
`run-online.ps1` kończy się bez drugiej kopii.

### 5. Restart safely

```powershell
$owner = (Get-NetTCPConnection -LocalPort 8088 | Select-Object -First 1).OwningProcess
taskkill /PID $owner /T /F
Start-Sleep -Seconds 2
$env:NVIDIA_API_KEY = (Get-Content "$env:USERPROFILE\API nvidia.txt" -Raw).Trim()
.\run-online.ps1 -Port 8088
```

**Expected:** one listener on `127.0.0.1:8088`; `/ready` returns `ok`.
**If it fails:** inspect the hidden PowerShell output or run in a visible terminal;
check the key and port.

### 6. Rebuild and release the APK

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
cd C:\Users\witek\Versus\mobile\android-native
.\gradlew.bat assembleRelease
```

Signing requires the release keystore. Use the existing local secret file:

```powershell
$p = Get-Content C:\Users\witek\Versus\secrets\keystore.properties
$env:EDGE_KEYSTORE = "C:\Users\witek\Versus\secrets\edge-release.jks"
$env:EDGE_KEYSTORE_PASSWORD = ($p | ? {$_ -like 'storePassword=*'}) -replace '^storePassword=',''
$env:EDGE_KEY_ALIAS = "edge"
$env:EDGE_KEY_PASSWORD = $env:EDGE_KEYSTORE_PASSWORD
.\gradlew.bat assembleRelease
```

Output: `app\build\outputs\apk\release\app-release.apk`.
Copy to `dist\Versus-0.5.0.apk`, verify:

```powershell
& "$env:ANDROID_HOME\build-tools\34.0.0\apksigner.bat" verify --verbose .\dist\Versus-0.5.0.apk
```

Release assets are attached to `https://github.com/Dremaus/Versus/releases`.

### 7. Change a model

Edit `run-online.ps1` or set env before start:

```powershell
$env:EDGE_MAIN_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
$env:EDGE_VISION_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
$env:EDGE_CODE_MODEL = "poolside/laguna-xs-2.1"
```

Restart, then check `/ready`. Do not point `vision` at a text-only model.

## Verification

- [ ] `GET /ready` returns `status=ok` and `configured=true`.
- [ ] `GET /` returns the Versus pairing screen.
- [ ] Pairing code creates a device token.
- [ ] Chat streaming returns `[DONE]`.
- [ ] Image upload routes to `vision` and returns a description.
- [ ] APK launch, token, model picker and file picker work.
- [ ] `tailscale funnel status` shows `/versus -> 8088` (jeśli używasz Funnela).
- [ ] `gh run list` shows the latest CI green.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `503 Brak klucza` | Key missing in server process | Set `NVIDIA_API_KEY`, restart |
| `502 upstream` | NIM 5xx/429 | Retry; check NVIDIA status/limit |
| `401` in app | Token revoked/expired | New pairing code |
| Public URL 502 | Local server down | Start server, check `127.0.0.1:8088` |
| Public URL DNS error | Tailscale/DNS | Check `tailscale status`, retry Funnel |
| APK `ERR_NAME_NOT_RESOLVED` | Emulator/phone DNS | Use HTTPS public URL; for local tests use `http://10.0.2.2:8088/` |
| Image not sent | File > 5 MB or wrong type | PNG/JPEG/WebP, max 5 MB |
| Vision 400/404 | Model doesn't accept images | Set `EDGE_VISION_MODEL` to Super VL |
| Duplicate start | Port already bound | Script exits if `/ready` is live; otherwise kill stale PID |

## Rollback

1. Stop the new process on 8088.
2. `git log --oneline -5`; checkout the previous known-good commit if needed.
3. Restore `server/.data` from backup (tokens, db, pairing).
4. Start with the previous env/model IDs.
5. Re-check `/ready` and one chat completion.
6. Remove autostart with `.\uninstall-autostart.ps1` if the host must stay clean.

## Escalation

| Situation | Contact | Method |
| --- | --- | --- |
| NVIDIA key invalid / quota | NVIDIA console | Rotate key, update local file |
| Tailscale Funnel broken | Tailscale admin console | Re-auth node, re-add `/edge` |
| GitHub release/CI broken | GitHub repo | `gh run view`, fix workflow |
| Data loss/corruption | Witek | Stop server, restore `.data` backup |

## History

| Date | Run by | Notes |
| --- | --- | --- |
| 2026-12-07 | agent | Online NIM, PWA, vision/docs, mikrofon, APK 0.5.0, autostart HKCU |
