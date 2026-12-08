# QA — Versus Online (7 grudnia 2026)

## Testy automatyczne

```text
cd server
.\.venv\Scripts\python -m pytest -q

223 passed, 4 skipped
```

Cztery testy są pominięte tylko na Windows, bo sprawdzają uprawnienia POSIX
(`0600`), symlink do `/etc/hostname` i ścieżki kontenera. Na Linuksie w CI nie ma
`skipif`; pełny zestaw to 227 testów.

Nowe pokrycie:

- `tests/test_nvidia.py` — payload OpenAI, nagłówek Bearer, SSE, 429 z retry,
  401 bez retry, katalog modeli, `ModelFallback` (404 → main, brak retry po
  rozpoczęciu strumienia, brak retry przy 401).
- `tests/test_api.py` — `/ready` bez sekretów, `/ready` degraded bez klucza,
  `/v1/meta`, CSP interfejsu, statyczny `/`, obraz `auto` → `vision`,
  `/v1/extract`, GitHub endpoints.
- `tests/test_router.py` — obraz trafia do `EDGE_VISION_MODEL`.
- `tests/test_extract.py` — TXT UTF-8/CP1250, JSON/MD, pusty plik, nieznany typ,
  XLSX, uszkodzony PDF.
- `tests/test_github.py` — public/token repos, autoryzacja, tree, base64 file,
  limit 100k, binaria/traversal, mapowanie 401/429.

## Live — serwer

| Krok | Wynik |
| --- | --- |
| `GET /ready` | `status=ok`, `provider=nvidia`, `configured=true` |
| Role modeli | router Bolt E4B, main Ultra 550B, alt/vision Super VL 120B, code Laguna XS 2.1 |
| `GET /` | 200, ciemny interfejs, brak błędów konsoli |
| `POST /v1/chat/completions` (`auto`, kod) | router → `code` → Laguna, poprawna odpowiedź |
| `POST /v1/chat/completions` (`auto`, rozmowa) | router → `main` → Ultra |
| `POST /v1/chat/completions` (`auto`, obraz) | router → `vision` → Super VL, „Czerwone.” |
| `POST /v1/extract` (`notatka.txt`) | 200, tekst + `chars` |
| `POST /v1/extract` (`edge-test.pdf`) | 200, 51 znaków z PDF |
| UI: dokument TXT | chip „162 B · 159 znaków”, streszczenie i ryzyko w odpowiedzi |
| SSE | strumień działa; `X-Versus-Model`, `X-Versus-Route`, `X-Versus-Conversation` |
| Publiczny URL | `https://dremauslab.pl/versus/` — Cloudflare Tunnel + Caddy na Acerze |
| `ready` przez publiczny URL | 200, ten sam JSON (sprawdzone z zewnątrz) |
| GitHub repos | `Dremaus/Versus`, `home-server`, `ekreator` itd. — token `Dremaus` |
| GitHub tree/file | root repo, `README.md` (5,1 KB) przez UI i API |
| GitHub → czat | „Wstaw do czatu”, pytanie o treść, odpowiedź modelu; tytuł rozmowy czysty (bez bloku kodu) |
| Repozytorium | `Dremaus/Versus` (rename z `Edge-llm`), release `v0.5.0`, homepage `https://dremauslab.pl/versus/` |
| Lighthouse (HTTP) | accessibility **100**, best practices **100**, SEO **100** |

## Live — interfejs webowy

| Krok | Wynik |
| --- | --- |
| Obraz z pliku | podgląd 64×64, nazwa, rozmiar, usuń |
| Dokument z pliku | TXT/MD/CSV/JSON/PDF/XLSX → `/v1/extract`, chip z liczbą znaków |
| Kompresja obrazu | canvas → max 1600 px → JPEG, bez EXIF |
| Wysyłka obrazu | user message z miniaturą, odpowiedź modelu vision |
| Licznik tokenów | końcowy chunk `usage` z NIM → badge „109 tok.” |
| Historia | tekst zapisany; obraz i plik źródłowy nie są trwale zapisywane |
| Klawiatura | Enter wysyła, Shift+Enter nowa linia; Ctrl/Cmd+K nowa rozmowa |
| Historia | wyszukiwanie i zmiana nazwy rozmowy; eksport do `.md`; usuwanie z potwierdzeniem |
| Dostępność | Lighthouse 100/100/100 |
| PWA | manifest + ikony 192/512 + aktywny service worker; network-first |
| Mobile | brak horizontal overflow, przycisk 48 px, sidebar off-canvas |

## Live — APK 0.5.0

| Krok | Wynik |
| --- | --- |
| Wydanie | `v0.5.0` (APK + zrzut) |
| Package | `pl.versus.app`, label „Versus”, token `vs_` |
| Build | Gradle 8.7 + AGP 8.5.2, `assembleRelease`, wrapper działa |
| Podpis | v2, RSA 4096, certyfikat `CN=Versus` |
| Emulator | Android 14 (API 34), x86_64 |
| Instalacja | `adb install -r` → Success |
| Start | `MainActivity` na wierzchu, brak FATAL |
| Ekran parowania | renderuje się, natywny pasek „Versus / Mikrofon / Ustawienia” |
| Token | „Mam już token” → token → czat |
| Wybór modelu | Auto, Ultra, Super VL, Bolt, Laguna |
| Wysyłka | wiadomość + strumieniowana odpowiedź |
| Wybór zdjęcia | systemowy picker (`onShowFileChooser`) → podgląd |
| Vision w APK | wybrane zdjęcie → Super VL → opis po polsku |
| Mikrofon | `RECORD_AUDIO` → systemowy `SpeechRecognizer`, stan „Słucham…” |
| Adres lokalny | `http://10.0.2.2:8088/` działa na emulatorze |
| Publiczny URL w emulatorze | `ERR_NAME_NOT_RESOLVED` (DNS emulatora; publiczny URL działa z zewnątrz) |
| Domyślny URL | `https://dremauslab.pl/versus/` |
| GitHub w APK | ten sam dialog „Repozytoria” w WebView |
| Release | debugowanie WebView wyłączone; debug tylko w buildzie debuggable |

Zrzuty: `dist/apk-versus-050.png`, `dist/apk-picked.png`, `dist/apk-vision.png`,
`dist/apk-mic5.png`, `dist/apk-local-chat.png`.

## Acer (produkcja)

- Host `fleet-home` / `192.168.100.119`, Ubuntu 24.04.5, Docker 29.1.3.
- Obraz `versus-online:0.5.0` wgrany przez `docker save`/`docker load`.
- Kontener `versus`: healthy, UID 10001, `cap_drop: ALL`, sieć `fleet-home`.
- `/ready` w kontenerze: `status=ok`, `provider=nvidia`.
- Publiczny `https://dremauslab.pl/versus/ready`: 200.
- Czat przez Cloudflare + Caddy: odpowiedź „OK”, badge `107 tok.`.
- GitHub przez publiczny UI: lista repo i `README.md`; tryb tokena.
- Caddy: backup `/opt/fleet/backups/caddy-20261207-023846`, rollback gotowy.
- Bez zmian DNS, tunnel ingress, routera i istniejących aplikacji `fleet-*`.

## Autostart

- `install-autostart.ps1` zapisuje wpis w `HKCU\...\Run` (bez admina).
- `run-online.ps1` wykrywa działający `/ready` i nie tworzy drugiej kopii.
- Test: ponowne `run-online.ps1` → „Versus już działa”, exit 0.
- `install-watchdog.ps1` dodaje zadanie co 5 min; test zadania nie zmienił PID
  (`before=46516 after=46516`).

## Docker / VPS

- `docker build` obrazu `versus-test:0.5.0`: **sukces**.
- `docker run` + `/health` i `/ready`: **healthy**, `provider=nvidia`.
- Chat w kontenerze: **„OK”** (Bolt E4B) po zamontowaniu lokalnego CA Avast;
  bez CA Docker Desktop zgłasza `CERTIFICATE_VERIFY_FAILED` (opis w `DEPLOY.md`).
- `docker compose -f deploy/docker-compose.online.yml config`: **OK**.
- Kontener: non-root UID 10001, `cap_drop: ALL`, port tylko `127.0.0.1`.

## CI

- Run `47726151634`: **success** — Python 3.10/3.12, Flutter, security-scan,
  shellcheck oraz nowy job **android** (`./gradlew assembleDebug`, artifact APK).

## Inne klucze

| Dostawca | Wynik | Wniosek |
| --- | --- | --- |
| Google Gemini | katalog 67 modeli działa; czat `gemini-3.5-flash` / `3.8-flash` → 503, `3.1-pro-preview` → 429 | nie nadaje się na dzisiejszy fallback |
| xAI Grok | `api.x.ai/v1/models` → 400 „Incorrect API key” | klucz nieprawidłowy, nie użyty |

## Bezpieczeństwo — sprawdzone

- Brak kluczy w repo: `git grep -n "nvapi-\|AIza\|xai-"` bez trafień (klucze w plikach
  poza repo).
- `.env`, `.data/`, `secrets/`, `*.jks` w `.gitignore`.
- CSP: `script-src 'self'` i `style-src 'self'`, bez `unsafe-inline`.
- `/ready` nie zwraca klucza ani adresów wewnętrznych.
- Token urządzenia: 256 bitów, na dysku tylko SHA-256.
- Rate limit per device, lockout po nieudanych próbach; `X-Forwarded-For` izoluje
  blokady między klientami za Funelem (test `test_forwarded_for_isolates_lockout_per_client`).
- Obrazy: tylko inline `data:`, bez pobierania URL-i (SSRF), bez EXIF.
- Dokumenty: ekstrakcja bez zapisu na dysk, limity 60 tys. znaków i 8 MB.
- WebView: brak `file://`, brak mixed content, SSL error anuluje, obce linki w przeglądarce.
- APK release: `WebView.setWebContentsDebuggingEnabled` tylko dla debuggable.

## Czego nie sprawdzono

- Fizycznego telefonu — tylko emulator Android 14.
- Długotrwałego obciążenia i limitów NIM przy wielu użytkownikach.
- Działania Funnela po restarcie komputera (URL jest stały, ale proces trzeba podnieść).
- Voice/STT w nowym web UI (starszy klient Flutter ma osobną ścieżkę).
