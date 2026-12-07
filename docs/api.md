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
| GET | `/v1/github/status` | tak | tryb public/token i login |
| GET | `/v1/github/repos` | tak | repozytoria użytkownika (read-only) |
| GET | `/v1/github/repos/{owner}/{repo}/tree` | tak | katalog repo |
| GET | `/v1/github/repos/{owner}/{repo}/file` | tak | treść pliku (max 100k znaków) |
| GET | `/` | nie | PWA: parowanie, czat, historia, wybór modelu |
| GET | `/manifest.webmanifest` | nie | manifest PWA |

Nagłówki błędów upstream: `502` dla awarii NIM, `503` dla braku klucza, `429` dla
limitu NIM. Strumień SSE może zawierać końcowe zdarzenie `{"error": "..."}` już po
nagłówkach HTTP; klient powinien je pokazać i zakończyć wiadomość.

Role modeli: `router`, `main`, `alt`, `vision`, `code`. Obrazy trafiają do `vision`.
Model `code` jest ponawiany na `main`, gdy NIM odrzuci go kodem 400/404/422.
Szczegóły: [ONLINE.md](ONLINE.md).
