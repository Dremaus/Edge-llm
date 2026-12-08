# API serwera urządzenia

Adres: `https://<urządzenie>.<tailnet>.ts.net` (przez `tailscale serve`). Serwer nasłuchuje tylko na `127.0.0.1:8080`.
Wszystkie endpointy poza `/health` i `/v1/pair` wymagają nagłówka `Authorization: Bearer <token>`.

| Metoda | Ścieżka | Opis |
| --- | --- | --- |
| GET | `/health` | Czy serwer działa (bez uwierzytelnienia) |
| POST | `/v1/pair` | Wymiana jednorazowego kodu z QR na token telefonu |
| GET | `/v1/models` | Dozwolone modele (`auto` + katalog) |
| POST | `/v1/chat/completions` | Czat w formacie OpenAI, z routerem i strumieniowaniem |
| POST | `/v1/agent` | Zadanie z narzędziami (kalkulator, czas, notatki); akcje zmieniające dane wymagają zgody |
| POST | `/v1/agent/actions/{id}` | Zgoda lub odmowa dla akcji agenta: `{"approve": true}` |
| GET / PATCH | `/v1/settings` | Język, model rozmów, stan kreatora |
| GET | `/v1/devices` | Sparowane telefony (bez tokenów); `current` = ten telefon |
| DELETE | `/v1/devices/me` | Wylogowanie: telefon unieważnia własny token |
| GET | `/v1/status` | Temperatura, pamięć, dysk, załadowane modele |
| GET | `/v1/conversations` | Lista rozmów tego telefonu |
| GET / DELETE | `/v1/conversations/{id}` | Jedna rozmowa / usunięcie |
| PATCH | `/v1/conversations/{id}` | Zmiana nazwy: `{"title": "Nowa nazwa"}` |
| DELETE | `/v1/conversations` | Usunięcie wszystkich rozmów tego telefonu |
| GET | `/v1/memory` | Notatki zapisane przez asystenta (pamięć), sekrety zamaskowane |
| DELETE | `/v1/memory/{id}` | Usunięcie wpisu pamięci |
| GET | `/v1/audit?limit=100` | Dziennik wykonanych narzędzi telefonu (tylko odczyt): narzędzie, decyzja (allow, deny, confirm_requested, confirmed, rejected), powód, czy się udało, czas w ms; argumenty maskowane i skrócone do 200 znaków, bez wyników i treści plików; do 2000 wpisów na telefon |
| GET | `/v1/files` | Pliki tego telefonu dla narzędzi agenta |
| POST | `/v1/files?name=…` | Wysłanie pliku (surowe bajty, do 20 MB; limit 500 plików i 300 MB). Odpowiedź: `{"name": …}` — serwer może dopisać „(2)” przy powtórzonej nazwie |
| DELETE | `/v1/files/{name}` | Usunięcie pliku |
| POST | `/v1/audio/transcriptions` | Mowa na tekst: surowe bajty nagrania (do 25 MB) -> `{"text": …}`; język z ustawień urządzenia; 503, gdy mowa wyłączona |

## Parowanie

```http
POST /v1/pair
{"code": "K7Q2-M9XA-3F", "device_name": "Pixel Witka"}

200 {"device_id": "a1b2c3d4", "token": "vs_..."}
401 kod nieprawidłowy lub wygasły · 429 zbyt wiele prób (blokada 30 min)
```

Kod generuje się na urządzeniu: `python -m app.security.pairing new` (QR zawiera `{"v":1,"url":"https://...","code":"..."}`).

## Czat

```http
POST /v1/chat/completions
{
  "model": "auto",
  "stream": true,
  "save": true,
  "messages": [{"role": "user", "content": "Cześć!"}]
}
```

- `model`: `auto` (router wybiera model) albo nazwa z `/v1/models`.
- `save: true` zakłada nową rozmowę; `conversation_id` dopisuje do istniejącej.
- Obrazy: `{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}}` — tylko inline, maks. 4.
- Parametry: `temperature` (0–2), `top_p` (0–1), `max_tokens` (≤ 4096), `stop` (≤ 4). Inne pola są ignorowane.

Nagłówki odpowiedzi: `X-Versus-Model` (użyty model), `X-Versus-Route` (`simple`/`chat`/`vision`/`code`/`multistep`), `X-Versus-Conversation` (id rozmowy).

## Ustawienia

```http
PATCH /v1/settings
{"language": "pl", "chat_model": "bielik", "onboarding_done": true}
```

`thinking`: `off` (domyślnie) | `short` | `full` — rozumowanie modeli, które je obsługują (lista w `EDGE_THINKING_MODELS`, domyślnie prefiks `qwen3`); `short` ustawia niski wysiłek i limit 1500 tokenów odpowiedzi. `language`: `pl` | `en`. `chat_model`: `qwen` | `bielik` (Bielik obsługuje rozmowy; zdjęcia zawsze trafiają do Qwen).

## Kody błędów

| Kod | Znaczenie | Co robi aplikacja |
| --- | --- | --- |
| 400 | Nieprawidłowe zapytanie | Pokazuje komunikat |
| 401 | Token nieważny lub unieważniony | Wraca do parowania |
| 404 | Rozmowa nie istnieje lub należy do innego telefonu | Odświeża listę |
| 411 / 413 | Brak `Content-Length` / zapytanie > 25 MB | Zmniejsza zdjęcie |
| 429 | Limit zapytań lub blokada po nieudanych próbach | Ponawia później |

## Agent z narzędziami

```http
POST /v1/agent
{"messages": [{"role": "user", "content": "Zanotuj: kupić mleko"}]}

200 {"status": "needs_confirmation", "action": {"id": "…", "tool": "save_note", "arguments": {"text": "kupić mleko"}}, "steps": [...]}
```

Aplikacja pokazuje użytkownikowi, co agent chce zrobić, i wysyła decyzję:

```http
POST /v1/agent/actions/{id}
{"approve": true}

200 {"status": "done", "content": "Zapisałem notatkę.", "steps": [...]}
```

- Narzędzia tylko do odczytu (kalkulator, czas, lista notatek) działają bez pytania.
- Zapis i akcje nieodwracalne zawsze czekają na zgodę; zgoda jest jednorazowa, ważna 10 minut i tylko dla telefonu, który zlecił zadanie.
- Wyniki narzędzi trafiają do modelu jako treść niezaufana (ochrona przed prompt injection); wiadomość `system` od klienta jest ignorowana.
- Dostęp do internetu i uruchamianie kodu są wyłączone.

## Tryb online (NVIDIA NIM)

W trybie `EDGE_PROVIDER=nvidia` dochodzą dwa publiczne endpointy diagnostyczne i
interfejs webowy:

| Metoda | Ścieżka | Auth | Opis |
| --- | --- | --- | --- |
| GET | `/ready` | nie | `provider`, `configured`, role modeli; bez klucza |
| GET | `/v1/meta` | tak | role modeli i `thinking_models` dla UI |
| POST | `/v1/extract?name=plik.pdf` | tak | tekst z dokumentu (TXT/MD/CSV/JSON/PDF/XLSX), bez zapisu |
| GET | `/v1/github/status` | tak + `repos` | tryb public/token i login; tylko właściciel |
| GET | `/v1/github/repos` | tak + `repos` | repozytoria użytkownika (read-only) |
| GET | `/v1/github/repos/{owner}/{repo}/tree` | tak + `repos` | katalog repo |
| GET | `/v1/github/repos/{owner}/{repo}/file` | tak + `repos` | treść pliku (max 100k znaków) |
| GET | `/` | nie | PWA: parowanie, czat, historia, wybór modelu |
| GET | `/manifest.webmanifest` | nie | manifest PWA |

Nagłówki błędów upstream: `502` dla awarii NIM, `503` dla braku klucza, `429` dla
limitu NIM. Strumień SSE może zawierać końcowe zdarzenie `{"error": "..."}` już po
nagłówkach HTTP; klient powinien je pokazać i zakończyć wiadomość.

Role modeli: `router`, `main`, `alt`, `vision`, `code`. Obrazy trafiają do `vision`.
Model `code` jest ponawiany na `main`, gdy NIM odrzuci go kodem 400/404/422.
Szczegóły: [ONLINE.md](ONLINE.md).

## Tokeny usługowe (integracje aplikacji)

Aplikacja nigdy nie dostaje tokenu właściciela. Operator tworzy osobny token z zakresem:

```bash
python -m app.security.tokens add-service signalsend "SignalSend prod" --scopes chat
python -m app.security.tokens add-service serwispro-stt "SerwisPro STT" --scopes stt
```

CLI zapisuje token do nowego pliku z uprawnieniami 0600 (domyślnie `token-<id>.txt` obok pliku tokenów) i pokazuje tylko ścieżkę. Opcjonalnie wskaż plik przez `--out <ścieżka>`. Po przekazaniu tokenu operator usuwa plik.

Zakresy: `chat`, `extract`, `stt`, `booth`, `web`. Token usługowy **nie ma** dostępu do `/v1/files`,
`/v1/agent`, `/v1/github`, `/v1/conversations`, `/v1/memory`, `/v1/settings`,
`/v1/devices`, `/v1/status`, `/v1/audit` ani `/v1/usage` — serwer zwraca 403,
zanim cokolwiek trafi do modelu. `GET /v1/models` i `/v1/meta` są dozwolone.

Profil aplikacji (`EDGE_APP_PROFILES_FILE`, domyślnie `/var/lib/versus/app-profiles.json`)
jest wybierany przez token (`app`), nie przez klienta. Profil ustawia prompt systemowy,
dozwolone modele, `max_tokens`, `temperature`, limity i wymusza `save: false`.
Odpowiedź ma nagłówek `X-Versus-Profile`. Brak profilu = 403.

Jeśli profil ma opcjonalne pole `notice`, odpowiedź czatu dla tokenu usługowego
zawiera dodatkowo top-level `notice`, obiekt `profile: {"key", "notice"}` oraz
nagłówek `X-Versus-Notice`. Nagłówek jest ASCII: tekst jest kodowany procentowo
jako UTF-8 (np. `Szkic%20AI%20%E2%80%94%20sprawd%C5%BA`), więc klient powinien
go zdekodować (`decodeURIComponent`). Kolejność odczytu po stronie klienta:
`notice` → `profile.notice` → `X-Versus-Notice`. Urządzenia sparowane (kind=device)
nie dostają notice ani profilu.

```http
POST /v1/chat/completions
Authorization: Bearer vs_...
{"model": "auto", "messages": [{"role": "user", "content": "..."}], "save": false}
```

- `model: auto` wybiera pierwszy model z profilu; inny model spoza profilu → 400.
- Wiadomość `system` klienta jest odrzucana i zastępowana promptem profilu.
- Limity: `rate_per_min` (429) i `daily_tokens` liczony od północy UTC (429).
- PII (PESEL, NIP, REGON, IBAN, telefon, e-mail) jest maskowane drugą warstwą
  przed wysłaniem do modelu; etykiety: `[PESEL]`, `[NIP]`, `[REGON]`, `[IBAN]`,
  `[TELEFON]`, `[E-MAIL]`.

### Odpowiedź ustrukturyzowana z cytatami

Gdy profil ma `structured: true`, klient wysyła źródła:

```http
POST /v1/chat/completions
{"messages": [{"role": "user", "content": "Jaka jest opłata?"}],
 "sources": [{"id": "art-12", "text": "Opłata wynosi 10 zł."}]}
```

Model odpowiada wyłącznie w JSON: `{"answer", "citations", "confidence", "notices"}`.
Serwer odrzuca cytat spoza `sources` (422, `code: invalid_citation`), niepoprawny
JSON (422, `code: invalid_response`) i duplikaty identyfikatorów (400). Treść źródeł
jest przekazywana w blokach `<<<UNTRUSTED id=...>>>` jako dane, nie polecenia.

### Tryb budki ZK/AS (`booth`)

Osobny profil `epapug-booth` i osobny endpoint. Token z zakresem `booth` nie ma
dostępu do czatu, plików ani agenta; token czatu nie ma dostępu do budki.

```http
POST /v1/booth/lookup
Authorization: Bearer vs_...
Content-Type: application/json

{"callId": "call-123", "transcript": "Co grozi za kradzież?"}
```

Albo `Content-Type: audio/wav` z nagraniem i nagłówkiem `X-Call-Id`. Odpowiedź
zawiera `answer` (tekst do TTS) i `citations` z dosłownymi fragmentami artykułów;
brak źródła kończy się `outcome: refused` z propozycją odczytu artykułu. Szczegóły:
`docs/BOOTH.md`, kontrakt: `docs/contracts/versus-booth.yaml`.

### Strona ePapug (`/v1/web/ask`)

Publiczny, anonimowy endpoint bez tokenu w przeglądarce. Ten sam rdzeń co budka:
wyszukiwanie w korpusie, odpowiedź z cytatami, walidator, odmowa bez źródła,
filtr szans/strategii. Limity per IP, długość pytania i kolejka; 429/503 przy
przeciążeniu, budka ma priorytet. CORS tylko dla `EDGE_WEB_ORIGINS`; bez sesji
i ciasteczek. `stream: true` zwraca SSE. Cytaty mają `fragment` zamiast `quote`.
Szczegóły: `docs/WEB.md`, kontrakt: `docs/contracts/versus-web.yaml`.

### Dziennik użycia

`GET /v1/usage?days=7` (tylko token urządzenia) zwraca wywołania per aplikacja:
liczba, tokeny wejścia/wyjścia, czas ostatniego wywołania. Tabela `usage_log`
nie ma kolumny z treścią zapytania ani odpowiedzi.
