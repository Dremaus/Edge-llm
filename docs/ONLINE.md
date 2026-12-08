# Versus Online — NVIDIA NIM + APK

Wersja online tego samego asystenta. Zamiast Ollamy na lokalnym urządzeniu używa
hostowanych modeli NVIDIA NIM przez API zgodne z OpenAI. Serwer nadal jest cienki:
router, walidacja, tokeny per urządzenie, historia i SSE. Klucz NVIDIA zostaje na
serwerze.

## Architektura

```text
Telefon / przeglądarka
  │  HTTPS (Tailscale Funnel lub Cloudflare Tunnel)
  ▼
FastAPI 127.0.0.1:8088
  ├─ /v1/pair            jednorazowy kod → token urządzenia
  ├─ /v1/chat/completions router + SSE
  ├─ /v1/meta            role modeli dla UI
  ├─ /v1/conversations   historia per device_id
  ├─ /v1/settings        język, preferencja modelu
  ├─ /ready              diagnostyka bez sekretów
  └─ /                   interfejs webowy (PWA) + źródło dla APK
  │
  └─ NVIDIA NIM (integrate.api.nvidia.com/v1)
       ├─ router  nvidia/nemotron-3.5-bolt-e4b
       ├─ main    nvidia/nemotron-3-ultra-550b-a55b
       ├─ alt     nvidia/nemotron-3.5-super-vl-120b-a12b
       ├─ vision  nvidia/nemotron-3.5-super-vl-120b-a12b
       └─ code    poolside/laguna-xs-2.1
```

Router działa według reguł, a potem jednej klasyfikacji małym modelem:

| Wejście | Model |
| --- | --- |
| obraz | `vision` (Super VL 120B) |
| kod, skrypt, strona, debug | `code`, gdy włączony; inaczej `main` |
| proste pytanie | `router` |
| rozmowa, wyjaśnianie, plan | `main` albo `alt`, gdy użytkownik wybierze Super VL |
| błąd klasyfikatora | `main` (bezpieczny fallback) |
| odrzucenie modelu `code` (400/404/422) | ponowienie na `main` |

## Modele i koszt

Role są mapowane na ID z katalogu NIM, nie na nazwy lokalnych plików GGUF. Domyślne
wartości można nadpisać zmiennymi `EDGE_ROUTER_MODEL`, `EDGE_MAIN_MODEL`,
`EDGE_ALT_MODEL`, `EDGE_VISION_MODEL`, `EDGE_CODE_MODEL`.

- **Ultra 550B** — największa jakość rozmowy i rozumowania, najwyższe opóźnienie.
- **Super VL 120B** — model vision do obrazów; dobry też do szybszych rozmów.
- **Bolt E4B** — klasyfikator routingu i krótkie odpowiedzi.
- **Laguna XS 2.1** — kod; można wyłączyć przez `EDGE_CODE_MODEL_ENABLED=0`.

Serwer nie loguje treści rozmów ani klucza. `NvidiaClient` ponawia 429/5xx z
wykładniczym opóźnieniem, ale tylko przed pierwszym bajtem strumienia. Gdy model
kodowy odpowie 400/404/422, `ModelFallback` ponawia na modelu głównym. Model
vision nie jest ponawiany na Ultra, bo Ultra odrzuca obrazy.

### Dostawcy zapasowi

Nie są włączeni domyślnie. Sprawdzone klucze:

- **Google Gemini** — katalog działa (m.in. `gemini-3.5-flash`, `gemini-3.8-flash`,
  `gemini-3.1-pro-preview`, `gemini-embedding-001`, `gemini-3.5-transcribe`), ale
  zapytania czatu zwracały 429 (limit) lub 503 (chwilowy brak modelu). Nie nadaje się
  na dzisiejszy fallback.
- **xAI Grok** — klucz odrzucony przez `api.x.ai` (400, incorrect API key). Nie użyty.

Gdy któryś z tych dostawców zacznie działać stabilnie, można dodać go jako drugi
`LLMClient` w `ModelFallback` bez zmiany interfejsu API.

## Uruchomienie na Windows

Wymagania: Python 3.10+, Tailscale (opcjonalnie), klucz NVIDIA.

```powershell
cd C:\Users\witek\Versus\server
$env:NVIDIA_API_KEY = (Get-Content "$env:USERPROFILE\API nvidia.txt" -Raw).Trim()
.\run-online.ps1 -Port 8088
```

Pierwsze uruchomienie tworzy `.venv`, instaluje zależności i wypisuje token
„Web”. Kolejne uruchomienia go nie powtarzają.

Publiczny adres przez Tailscale Funnel:

```powershell
.\run-online.ps1 -Port 8088 -Tunnel
```

Skrypt dodaje ścieżkę `/versus` do istniejącego Funnela:

```text
https://dremauslab.pl/versus/
```

Nie zastępuje roota ani pozostałych portów. Aby cofnąć:

```powershell
tailscale funnel --set-path=/versus off
```

Alternatywnie dowolny tunel HTTPS (Cloudflare, nginx, Caddy) może proxować do
`http://127.0.0.1:8088`. Pamiętaj o `X-Accel-Buffering: no` i braku kompresji dla SSE.

## Uruchomienie na Linux

```bash
cd server
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
export NVIDIA_API_KEY=...
export EDGE_PROVIDER=nvidia
export EDGE_TOKENS_FILE=/var/lib/versus/tokens.json
export EDGE_DB_FILE=/var/lib/versus/versus.db
export EDGE_PAIRING_FILE=/var/lib/versus/pairing.json
export EDGE_FILES_DIR=/var/lib/versus/files
python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8088
```

Na produkcji uruchamiaj jako usługę systemd, za tunelem; nie wystawiaj portu
`8088` bezpośrednio na świat.

## Parowanie telefonu

Kod jednorazowy (domyślnie ważny 10 minut):

```powershell
cd C:\Users\witek\Versus\server
$env:EDGE_TOKENS_FILE = "$PWD\.data\tokens.json"
$env:EDGE_PAIRING_FILE = "$PWD\.data\pairing.json"
$env:EDGE_PUBLIC_URL = "https://dremauslab.pl/versus/"
.\.venv\Scripts\python -m app.security.pairing new
```

Na Acerze (kody dla testerów, np. 10 sztuk ważnych dobę):

```powershell
ssh @sshArgs "docker exec -e EDGE_PAIRING_TTL_S=86400 versus python -m app.security.pairing new 10"
```

`new N` tworzy 1–50 kodów; każdy jest jednorazowy i ma 50 bitów losowości.
`EDGE_PAIRING_TTL_S` ustawia TTL w sekundach (60 s – 7 dni; domyślnie 600).
Po 10 błędnych próbach wszystkie aktywne kody są unieważniane. Wygenerowanie
kodu jest możliwe tylko lokalnie na serwerze — nie ma do tego endpointu HTTP.

W aplikacji lub przeglądarce wybierz **Mam już token** albo wpisz kod w polu
„Kod parowania”. Token zostaje w `localStorage` WebView.

Ręczny token:

```powershell
.\.venv\Scripts\python -m app.security.tokens add "Telefon"
```

CLI zapisuje token do nowego pliku z uprawnieniami 0600 (domyślnie `token-<id>.txt`
obok pliku tokenów) i pokazuje tylko ścieżkę. Opcjonalnie wskaż plik przez
`--out <ścieżka>`. Po przekazaniu tokenu operator usuwa plik.

Unieważnienie:

```powershell
.\.venv\Scripts\python -m app.security.tokens list
.\.venv\Scripts\python -m app.security.tokens revoke <id>
```

## PWA

Interfejs jest instalowalną PWA: `manifest.webmanifest`, ikony 192/512 i service
worker `sw.js`. Strategia to network-first: online zawsze świeży HTML/JS/CSS,
offline ostatnia kopia z cache. API (`/v1/*`) i `/ready` nie są cache'owane.
Rejestracja działa na HTTPS i `localhost`; w WebView testowym po HTTP może zostać
pominięta.

## GitHub

Versus ma wbudowaną przeglądarkę repozytoriów (przycisk **Repozytoria**):
lista repo, katalogi, podgląd pliku i „Wstaw do czatu”. Dostęp jest **read-only**.

```dotenv
GITHUB_TOKEN=github_pat_...
GITHUB_USER=Dremaus
```

Endpointy:

- `GET /v1/github/status`
- `GET /v1/github/repos?limit=50`
- `GET /v1/github/repos/{owner}/{repo}/tree?path=&ref=`
- `GET /v1/github/repos/{owner}/{repo}/file?path=&ref=`

Token jest opcjonalny; bez niego działają publiczne repozytoria. Na produkcji
użyj fine-grained PAT z `Contents: read` i `Metadata: read`. Versus nie tworzy
commitów, issue ani nie zmienia ustawień repo.

## Autostart

Po jednorazowym uruchomieniu serwera można dodać start przy logowaniu:

```powershell
cd C:\Users\witek\Versus\server
.\install-autostart.ps1 -Port 8088
```

Wpis trafia do `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (bez uprawnień
administratora). Skrypt `run-online.ps1` najpierw sprawdza `/ready`; jeśli usługa
już działa, kończy się bez tworzenia drugiej kopii. Ręczny start w tle:
`start-edge.cmd`. Usunięcie:

```powershell
.\uninstall-autostart.ps1
```

Watchdog (opcjonalny): co 5 minut sprawdza `/ready` i w razie potrzeby uruchamia
`start-edge.cmd`. `run-online.ps1` nie tworzy drugiej kopii, jeśli usługa żyje.

```powershell
.\install-watchdog.ps1 -Minutes 5
.\uninstall-watchdog.ps1
```

Pełna procedura start/stop/restart i rollback: [RUNBOOK.md](RUNBOOK.md).

## APK

APK to cienki, hardeningowany wrapper WebView. Domyślnie otwiera
`https://dremauslab.pl/versus/`. Adres można zmienić w **Ustawienia**
w natywnym pasku u góry.

Build debug:

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
cd C:\Users\witek\Versus\mobile\android-native
C:\Users\witek\gradle-8.7\bin\gradle.bat assembleDebug
```

Plik: `app/build/outputs/apk/debug/app-debug.apk`.

Build release podpisany:

```powershell
keytool -genkeypair -v -keystore C:\Users\witek\Versus\secrets\edge-release.jks `
  -alias edge -keyalg RSA -keysize 4096 -validity 10000
$env:EDGE_KEYSTORE = "C:\Users\witek\Versus\secrets\edge-release.jks"
$env:EDGE_KEYSTORE_PASSWORD = "..."
$env:EDGE_KEY_ALIAS = "edge"
$env:EDGE_KEY_PASSWORD = "..."
C:\Users\witek\gradle-8.7\bin\gradle.bat assembleRelease
```

Plik: `app/build/outputs/apk/release/app-release.apk`.

Instalacja:

```powershell
adb install -r app\build\outputs\apk\release\app-release.apk
```

### Hardening WebView

- `JavaScriptEnabled` + `DomStorageEnabled` tylko dla własnego originu.
- `allowFileAccess=false`, `allowContentAccess=false`, brak dostępu z `file://`.
- `MIXED_CONTENT_NEVER_ALLOW`, SSL error anuluje połączenie.
- Linki do obcych hostów otwierają przeglądarkę, nie WebView.
- Debugowanie WebView tylko w buildzie debuggable; release ma wyłączone.
- HTTP dozwolone wyłącznie dla `localhost`, `127.0.0.1`, `10.0.2.2`.
- Token nie jest wpisany w APK; pochodzi z parowania.

### Mikrofon w APK

Pasek natywny ma przycisk **Mikrofon**. Używa systemowego `SpeechRecognizer`
(`pl-PL`), a rozpoznany tekst jest wstawiany do pola wiadomości przez mostek
`window.versusInsertText`. Dźwięk jest przetwarzany przez usługę rozpoznawania mowy
Androida (zwykle Google), nie przez serwer Versus. APK prosi o `RECORD_AUDIO`
dopiero po pierwszym kliknięciu. Na emulatorze bez mikrofonu może pojawić się
komunikat o braku usługi; na telefonie z usługą mowy działa.

## Obrazy i dokumenty

Interfejs webowy przyjmuje:

- **obrazy**: PNG, JPEG, WebP do 5 MB; klient zmniejsza do 1600 px i koduje JPEG
  bez EXIF, potem wysyła inline `data:image/jpeg;base64,...`;
- **dokumenty**: TXT, MD, CSV, JSON, LOG, TSV, PDF, XLSX do 8 MB; serwer wyciąga
  tekst (`POST /v1/extract`) i wkleja go do wiadomości, bez zapisu pliku.

APK otwiera systemowy wybór plików (`WebChromeClient.onShowFileChooser`), więc ten
sam mechanizm działa na telefonie.

- Router kieruje obraz do `EDGE_VISION_MODEL` (Super VL 120B).
- Po strumieniu UI pokazuje licznik tokenów z końcowego `usage` NIM.
- Serwer nie pobiera zdjęć z URL-i; przyjmuje wyłącznie inline `data:`.
- W historii zapisywany jest tekst wiadomości; obraz i oryginalny plik nie są
  trwale zapisywane.
- Limity: 4 obrazy na zapytanie, 8 MB base64, 60 000 znaków z dokumentu, body 8 MB.

## API

| Metoda | Ścieżka | Auth | Opis |
| --- | --- | --- | --- |
| GET | `/health` | nie | liveness |
| GET | `/ready` | nie | provider, modele, `configured` |
| POST | `/v1/pair` | nie | kod → token |
| GET | `/v1/models` | tak | dozwolone modele |
| GET | `/v1/meta` | tak | role modeli |
| POST | `/v1/chat/completions` | tak | `stream: true` = SSE |
| POST | `/v1/extract?name=plik.pdf` | tak | tekst z TXT/MD/CSV/JSON/PDF/XLSX (bez zapisu) |
| GET | `/v1/conversations` | tak | historia urządzenia |
| GET/PATCH/DELETE | `/v1/conversations/{id}` | tak | jedna rozmowa / nazwa / usunięcie |
| GET/PATCH | `/v1/settings` | tak | język, preferencja |
| DELETE | `/v1/devices/me` | tak | wylogowanie |

Przykład:

```bash
curl -N https://dremauslab.pl/versus/v1/chat/completions \
  -H "Authorization: Bearer vs_..." \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","stream":true,"messages":[{"role":"user","content":"Cześć"}]}'
```

## Bezpieczeństwo

- Klucz NVIDIA wyłącznie w `NVIDIA_API_KEY`; `.env`, `.data/`, `*.jks` są w `.gitignore`.
- Token urządzenia ma 256 bitów entropii; na dysku tylko SHA-256.
- Tokeny można unieważniać bez restartu.
- Limit zapytań per urządzenie i blokada po nieudanych próbach.
- Rozmiar body i liczba wiadomości są ograniczone.
- Obrazy tylko inline `data:image/...`; brak pobierania URL-i (SSRF).
- CSP interfejsu: `default-src 'self'`, `script-src 'self'`, `style-src 'self'`, bez `unsafe-inline`.
- Nagłówki: `nosniff`, `DENY`, `no-referrer`, HSTS.
- Logi nie zawierają treści rozmów ani tokenów.

## Testy

```powershell
cd server
.\.venv\Scripts\python -m pytest -q
```

Nowe testy online: `tests/test_nvidia.py` (payload, SSE, 429, 401, katalog modeli,
fallback modelu kodowego) oraz testy `/ready`, `/v1/meta` i CSP interfejsu w
`tests/test_api.py`.

## Diagnostyka

| Objaw | Sprawdź |
| --- | --- |
| `503 Brak klucza NVIDIA_API_KEY` | zmienna w procesie serwera, nie tylko w terminalu |
| `502 NVIDIA NIM jest chwilowo niedostępny` | status NIM, limity, ponów |
| `401 Klucz NVIDIA jest nieprawidłowy` | rotacja klucza |
| `400 Niedozwolony model` | ID musi być w `allowed_models` |
| brak streamingu | tunel/proxy buforuje; wyłącz buffering i kompresję |
| APK: brak połączenia | `https://dremauslab.pl/versus/` i certyfikat; ustawienia adresu |
| APK: biały ekran | sprawdź `adb logcat -s Versus` i CSP |

## Ograniczenia

- Jeden operator; brak multi-tenant i rozliczeń.
- NIM ma limity i zmienne opóźnienia; model 550B może odpowiadać kilkanaście sekund.
- Web UI obsługuje tekst; głos, pliki i agent tools są w starszym kliencie Flutter,
  ale nie w tym interfejsie.
- Tailscale Funnel jest wygodny, ale zależny od komputera, na którym działa serwer.
- Aby produkt działał całą dobę, przenieś serwer na mały VPS/Linux i podłącz domenę.
