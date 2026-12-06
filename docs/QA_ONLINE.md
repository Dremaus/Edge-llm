# QA — Edge LLM Online (6 grudnia 2026)

## Testy automatyczne

```text
cd server
.\.venv\Scripts\python -m pytest -q

203 passed, 4 skipped
```

Cztery testy są pominięte tylko na Windows, bo sprawdzają uprawnienia POSIX
(`0600`), symlink do `/etc/hostname` i ścieżki kontenera. Na Linuksie w CI nie ma
`skipif`; pełny zestaw to 207 testów.

Nowe pokrycie:

- `tests/test_nvidia.py` — payload OpenAI, nagłówek Bearer, SSE, 429 z retry,
  401 bez retry, katalog modeli, `ModelFallback` (404 → main, brak retry po
  rozpoczęciu strumienia, brak retry przy 401).
- `tests/test_api.py` — `/ready` bez sekretów, `/ready` degraded bez klucza,
  `/v1/meta`, CSP interfejsu, statyczny `/`.

## Live — serwer

| Krok | Wynik |
| --- | --- |
| `GET /ready` | `status=ok`, `provider=nvidia`, `configured=true` |
| Role modeli | router Bolt E4B, main Ultra 550B, alt Super VL 120B, code Laguna XS 2.1 |
| `GET /` | 200, ciemny interfejs, brak błędów konsoli |
| `POST /v1/chat/completions` (`auto`, kod) | router → `code` → Laguna, poprawna odpowiedź |
| `POST /v1/chat/completions` (`auto`, rozmowa) | router → `main` → Ultra |
| SSE | strumień działa; `X-Edge-Model`, `X-Edge-Route`, `X-Edge-Conversation` |
| Publiczny URL | `https://gabaryt.taildc8d03.ts.net/edge/` przez Tailscale Funnel |
| `ready` przez publiczny URL | 200, ten sam JSON (sprawdzone z zewnątrz) |
| Lighthouse (HTTP) | accessibility **100**, best practices **100**, SEO **100** |

## Live — APK

| Krok | Wynik |
| --- | --- |
| Wydanie | [v0.2.0](https://github.com/Dremaus/Edge-llm/releases/tag/v0.2.0) z APK i zrzutem |
| Build | Gradle 8.7 + AGP 8.5.2, `assembleRelease` |
| Podpis | v2, RSA 4096, certyfikat `CN=Edge LLM` |
| Emulator | Android 14 (API 34), x86_64 |
| Instalacja | `adb install -r` → Success |
| Start | `MainActivity` na wierzchu, brak FATAL |
| Ekran parowania | renderuje się, natywny pasek „Edge LLM / Ustawienia” |
| Token | „Mam już token” → token → czat |
| Wybór modelu | lista: Auto, Ultra, Super VL, Bolt, Laguna |
| Wysyłka | wiadomość + strumieniowana odpowiedź w WebView |
| Release | debugowanie WebView wyłączone; debug tylko w buildzie debuggable |

Zrzuty: `dist/apk-release.png`, `dist/apk-screen-7.png`, `dist/apk-screen-10.png`.

## Inne klucze

| Dostawca | Wynik | Wniosek |
| --- | --- | --- |
| Google Gemini | katalog 67 modeli działa; czat `gemini-3.5-flash` / `3.8-flash` → 503, `3.1-pro-preview` → 429 | nie nadaje się na dzisiejszy fallback |
| xAI Grok | `api.x.ai/v1/models` → 400 „Incorrect API key” | klucz nieprawidłowy, nie użyty |

## Bezpieczeństwo — sprawdzone

- Brak kluczy w repo: `git grep -n "nvapi-\|AIza\|xai-"` bez trafień (klucze w plikach
  poza repo).
- `.env`, `.data/`, `secrets/`, `*.jks` w `.gitignore`.
- CSP: `script-src 'self'`, bez `unsafe-inline` dla skryptów.
- `/ready` nie zwraca klucza ani adresów wewnętrznych.
- Token urządzenia: 256 bitów, na dysku tylko SHA-256.
- Rate limit per device, lockout po nieudanych próbach.
- WebView: brak `file://`, brak mixed content, SSL error anuluje, obce linki w przeglądarce.
- APK release: `WebView.setWebContentsDebuggingEnabled` tylko dla debuggable.

## Czego nie sprawdzono

- Fizycznego telefonu — tylko emulator Android 14.
- Długotrwałego obciążenia i limitów NIM przy wielu użytkownikach.
- Działania Funnela po restarcie komputera (URL jest stały, ale proces trzeba podnieść).
- Voice/STT i uploadów w nowym web UI (są w starszym kliencie Flutter).
