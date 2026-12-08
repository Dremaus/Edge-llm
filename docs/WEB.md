# Strona ePapug (`epapug-web`)

Stan: 2026-12-08. Decyzja właściciela: strona internetowa ePapug też korzysta
z Versus. Ten sam rdzeń co budka (wyszukiwanie w korpusie, odpowiedź z cytatami,
walidator, odmowa bez źródła, filtr szans/strategii, PII/kanarki), ale endpoint
jest **publiczny i anonimowy**: bez tokenu w przeglądarce, bez sesji i ciasteczek.

## Różnice względem budki

| | Budka (`epapug-booth`) | Strona (`epapug-web`) |
| --- | --- | --- |
| Dostęp | token usługowy + HMAC | anonimowy, bez tokenu |
| Limit | limit aplikacji + dzienny | per IP, długość pytania, kolejka |
| Kolejka | brak (priorytet) | czeka; przy przeciążeniu 503 |
| CORS | n/d | tylko dokładne Origin ePapug |
| Odpowiedź | JSON | JSON albo SSE (`stream: true`) |
| Cytat | `quote` | `fragment` |
| Pamięć | brak sesji | brak sesji i ciasteczek |

**Budka ma pierwszeństwo:** gdy aktywne jest żądanie budki, nowe żądania web
czekają. Web ma własny limit współbieżności; budka go nie zajmuje.

## Endpoint

`POST /v1/web/ask`, `Content-Type: application/json`, bez `Authorization`.

```json
{"question": "Co grozi za kradzież?", "stream": false}
```

- `question`: wymagane, 1–`EDGE_WEB_MAX_QUESTION_CHARS` znaków (domyślnie 500).
- `stream`: opcjonalne `true` → SSE; `false`/brak → JSON.
- Brak `callId` — serwer generuje `web-…` wyłącznie do logów jako skrót.
- Nieznane pola → 400; za długie pytanie → 413; puste → 400.

Odpowiedź JSON `outcome: ok`:

```json
{
  "outcome": "ok",
  "stateDate": "2026-09-27",
  "answer": "Stan prawny: 2026-09-27. To informacja prawna, nie porada. ... [1].",
  "citations": [
    {"actSlug": "kk", "article": "278", "stateDate": "2026-09-27", "fragment": "..."}
  ],
  "candidates": [{"actSlug": "kk", "article": "278", "segmentId": "kk-art-278", "label": "art. 278 Kodeks karny"}]
}
```

Odmowa `200` z `outcome: refused`, `stateDate` (albo pusty), `reason`, `message`,
`candidates` (z `label`); bez `answer`. `reason: timeout` oznacza przekroczenie
czasu modelu/STT. `GET /v1/web/health` działa bez tokenu i bez konfiguracji.
`answer` ma limit 1500 znaków; marker `[n]` wskazuje `citations[n-1]` (1-based).

SSE (`stream: true`):

```
data: {"type":"chunk","text":"Stan prawny: ..."}
data: {"type":"done","stateDate":"...","citations":[...],"candidates":[...]}
data: [DONE]
```

Błędy: `400 invalid_request`, `413 question_too_long`, `429 rate_limited`,
`503 busy`/`web_unavailable`. Odpowiedzi błędów mają stały tekst z mapy kodów.

## CORS i prywatność

- `EDGE_WEB_ORIGINS` = dokładna lista Origin (po przecinku). Inny Origin → 403.
- Nagłówki: `Access-Control-Allow-Origin: <origin>`, `Vary: Origin`,
  `Access-Control-Allow-Methods: POST, OPTIONS`, `Access-Control-Allow-Headers: Content-Type`.
- **Bez** `Access-Control-Allow-Credentials`, bez `Set-Cookie`, bez sesji.
- `Cache-Control: no-store`; odpowiedzi nie są cache’owane współdzielnie.
- Logi: wynik, czas, długość odpowiedzi, liczba cytatów, **skrót SHA-256 IP**;
  bez pytania, odpowiedzi ani surowego IP.
- PII maskowane przed modelem; kanarek w pytaniu → `422 injection_echo`.

## Limity i przeciążenie

| Mechanizm | Zmienna | Zachowanie |
| --- | --- | --- |
| Limit per IP | `EDGE_WEB_RATE_PER_MIN`, `EDGE_WEB_BURST` | 429 |
| Długość pytania | `EDGE_WEB_MAX_QUESTION_CHARS` | 413 |
| Współbieżność | `EDGE_WEB_MAX_CONCURRENT` | kolejka |
| Długość kolejki | `EDGE_WEB_QUEUE_SIZE` | natychmiast 503 |
| Czas w kolejce | `EDGE_WEB_QUEUE_TIMEOUT_S` | 503 |
| Priorytet budki | wewnętrzny | web czeka, budka nie |

Limit per IP działa na `client_key` (pierwszy `X-Forwarded-For` za zaufanym
proxy). Caddy musi nadpisywać ten nagłówek; inaczej wszyscy dzielą jeden limit.

## Dostawca modelu i STT

Tak jak w budce: `provider`/`stt_provider` = `nim` (domyślnie) albo `local`,
z opcjonalnym `endpoint`/`stt_endpoint`. Przełączenie na mini PC to zmiana JSON.
Dla NIM obowiązuje to samo ryzyko: NVIDIA jako podmiot przetwarzający, trial nie
pozwala na produkcję i pozwala używać treści; produkcja wymaga płatnego planu
i umowy powierzenia. Do tego czasu demo tylko na danych fikcyjnych.

## Wydajność

Pomiar lokalny (Windows, CPU, tryb ekstrakcyjny, prawdziwy korpus): patrz
`docs/models/RESULTS-epapug-web.md`. p95 endpointu ok. 18 ms; przepustowość
sekwencyjna ok. 98 req/s (bez modelu). Z modelem językowym wąskim gardłem jest
generacja: przy 20 tok/s i odpowiedzi ~700 znaków to ok. 10–25 s na żądanie,
czyli ok. 0,04–0,1 req/s na jeden model. Dlatego kolejka i priorytet budki są
obowiązkowe. Na Acerze (7 GB, brak Ollamy/whispera) lokalny model nie działa;
docelowy mini PC: 16 GB minimum, 32 GB zalecane, iGPU Vulkan/ROCm, Bielik/Qwen 4B,
whisper large-v3-turbo. Szczegóły i oczekiwane p95: `docs/BOOTH.md`.

## Wdrożenie

Proxy w Caddy (domena ePapug → Versus, CORS, nagłówki) robi orkiestrator po
merge. Ten PR **nie wdraża** niczego i nie zmienia DNS ani Cloudflare.

Kontrakt: `docs/contracts/versus-web.yaml`. ePapug `main` nie ma jeszcze operacji
web w `packages/provider-contracts`; kształt przyjęty z zadania, różnice w PR.
