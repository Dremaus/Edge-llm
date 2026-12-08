# Tryb budki ZK/AS (`epapug-booth`)

Stan: 2026-12-08. Decyzja właściciela: Versus odpowiada głosem w budce ZK/AS.
To zastępuje wcześniejszy wariant „tylko wyszukiwanie”. Obowiązuje: walidacja
cytatów, odmowa bez źródła, filtr ocen szans i strategii, maskowanie PII przed
wysłaniem do modelu, brak zapisu audio i transkryptu, logi tylko z metadanymi.

## Granica z ePapug

ePapug (ADR-0002, ADR-0007) nie pozwala modelowi ustalać prawa. Versus:

1. rozpoznaje mowę (whisper albo endpoint STT z konfiguracji, język polski),
2. wyszukuje artykuły w read-only korpusie `public/corpus`,
3. układa krótką odpowiedź **wyłącznie z wyszukanych fragmentów** i zwraca tekst
   do syntezy po stronie ePapug.

Każde twierdzenie prawne ma cytat; brak źródła albo błąd walidacji kończy się
odmową z propozycją odczytu artykułu.

## Dostawca: NIM (domyślnie) albo lokalny mini PC

Profil wybiera dostawcę modelu i STT. Przełączenie to **zmiana JSON, bez zmian
w kodzie**:

```json
{
  "provider": "nim",
  "endpoint": "https://integrate.api.nvidia.com/v1",
  "stt_provider": "nim",
  "stt_endpoint": "https://integrate.api.nvidia.com/v1/audio/transcriptions",
  "stt_model": "whisper-1"
}
```

albo:

```json
{
  "provider": "local",
  "endpoint": "http://127.0.0.1:11434/v1",
  "stt_provider": "local",
  "stt_endpoint": "http://127.0.0.1:8081"
}
```

- `provider`/`stt_provider`: `nim` (domyślnie) albo `local`; wartości spoza tej
  pary są odrzucane przez walidację profili.
- `endpoint`/`stt_endpoint`: opcjonalne; brak = `EDGE_NVIDIA_BASE_URL`,
  `EDGE_OLLAMA_URL` albo `EDGE_WHISPER_URL`.
- Klucze wyłącznie w env serwera (`NVIDIA_API_KEY`), nigdy w profilu, repo ani logach.
- `provider` i `stt_provider` mogą się różnić: np. NIM dla odpowiedzi + lokalny
  whisper, gdy endpoint STT NIM nie jest dostępny.

**Ryzyko i decyzja właściciela (NIM):** NVIDIA jest podmiotem przetwarzającym
dane; dla budki dotyczą one spraw karnych, czyli danych szczególnej kategorii
(art. 10 RODO). Warunki triala NIM nie pozwalają na produkcję i pozwalają NVIDIA
używać treści do ulepszania produktów. Produkcja wymaga płatnego planu z umową
powierzenia i oceną DPIA; **do tego czasu tylko demo na danych fikcyjnych**.
Docelowo przełączenie na mini PC jest zmianą konfiguracji (bez chmury).

## Acer a modele lokalne

Acer ma 7 GB RAM (ok. 5 GB zajęte przez usługi), 4 rdzenie i starą kartę AMD
Mobility Radeon HD 5650 bez CUDA; **nie ma na nim Ollamy ani whispera**. Nie
zakładamy, że model lokalny tam działa i nie mierzymy tam p95.

Minimalne wymagania mini PC (decyzja właściciela, do potwierdzenia pomiarem):

| Element | Minimum | Zalecane |
| --- | --- | --- |
| RAM | 16 GB DDR5 dwukanałowo | **32 GB DDR5** (model 4B Q8 + whisper + OS) |
| GPU | iGPU Vulkan/ROCm (Radeon 780M/860M) | Radeon 890M / mocniejsze, 8 GB+ VRAM |
| Model odpowiedzi | Qwen3.5 4B Q4 / Bielik 4.5B Q4 | Bielik 4.5B Q8 (polski) |
| STT | whisper.cpp large-v3-turbo q5_0, 4 wątki | jak wyżej, z cache |
| Dysk | 20 GB na modele | 1 TB NVMe |
| Oczekiwany p95 | 15–30 s na odpowiedź (60–90 s mowy) | 10–20 s |

Szacunek: STT 2–5 s dla 10 s mowy; generacja 10–25 s przy ~20 tok/s; wyszukiwanie
i walidacja < 50 ms. Na Acerze (7 GB, brak modeli) te wartości są nieosiągalne —
dlatego demo idzie przez NIM, a nie przez lokalny model.

## Przepływ

```
ivr-gateway (ePapug)
  ├─ audio  ──> POST /v1/booth/lookup  (audio/*)
  └─ transkrypt ─> POST /v1/booth/lookup (application/json)
                       ├─ STT (NIM albo local whisper)
                       ├─ filtr PII + kanarków
                       ├─ wyszukiwanie BM25 + synonimy + odmiana
                       ├─ model (NIM albo lokalna Ollama) — parafraza
                       ├─ walidator: cytat istnieje i zgadza się z tekstem
                       ├─ filtr wyjścia: szanse/strategia/PII/kanarki
                       └─ odpowiedź: answer + citations (tekst do TTS)
```

## Kontrakt

Pełny opis: `docs/contracts/versus-booth.yaml`. ePapug na `main` nie ma jeszcze
`openapi/versus-booth.yaml` ani wpisu w `packages/provider-contracts`; ten PR
przyjmuje kształt z zadania i opisuje różnice w opisie PR.

`POST /v1/booth/lookup`, `Authorization: Bearer <token usługowy>`, HMAC opcjonalny
(w produkcji wymagany). Wejście: JSON `{callId, transcript}` albo
`{callId, audioBase64, audioFormat}`, albo surowe `audio/*` z `X-Call-Id`.

Odpowiedź `outcome: ok`:

```json
{
  "callId": "call-123",
  "outcome": "ok",
  "stateDate": "2026-09-27",
  "answer": "Stan prawny: 2026-09-27. To informacja prawna, nie porada. ... [1].",
  "citations": [
    {"actSlug": "kk", "article": "278", "stateDate": "2026-09-27", "quote": "..."}
  ],
  "candidates": [{"actSlug": "kk", "article": "278", "segmentId": "kk-art-278", "label": "art. 278 Kodeks karny"}]
}
```

Odmowa `outcome: refused` ma `stateDate` (najnowszy stan źródeł albo pusty),
`reason`, `message` i `candidates` (propozycje odczytu), bez `answer`. Kody:
`empty_transcript`, `out_of_scope`, `no_source`, `below_threshold`,
`invalid_citation`, `invalid_answer`, `unsafe_advice`, `answer_unavailable`,
`timeout`, `invalid_ranking`. `GET /v1/booth/health` działa bez tokenu i nie
ujawnia konfiguracji ani ścieżek. Gdy `EDGE_BOOTH_CORPUS_DIR` jest ustawiony,
dodaje pole `corpus`: `loading`, `ready` albo `error`. `answer` ma limit 1500
znaków; marker `[n]` wskazuje `citations[n-1]` (1-based).

## Walidator i filtr wyjścia

1. `segmentId` cytatu pochodzi z wyszukanych źródeł i istnieje w korpusie.
2. `quote` po normalizacji białych znaków jest dosłownym fragmentem artykułu.
3. Każdy marker `[n]` wskazuje istniejący cytat; każde zdanie ma cytat; żaden
   cytat nie jest nieużyty.
4. Długość odpowiedzi mieści się w limicie (60–90 s mowy).
5. Filtr blokuje „radzę”, „szanse”, „wygrasz”, „powinieneś”, strategię i ocenę
   szans; PII i kanarki są maskowane, kanarek w odpowiedzi → `422 injection_echo`.

Odpowiedź ekstrakcyjna (`EDGE_BOOTH_ANSWER_MODE=extractive`) składa się z
dosłownych fragmentów i jest oznaczona `verbatim`; filtr rad nie dotyczy wtedy
słów z samej ustawy (np. „powinien” w art. 292 k.k.).

## Konfiguracja (nazwy zmiennych, bez wartości)

| Zmienna | Znaczenie |
| --- | --- |
| `EDGE_BOOTH_CORPUS_DIR` | read-only korpus (`acts/`, opcjonalnie `procedures/`); pusty = 503 |
| `EDGE_BOOTH_HMAC_SECRET` | sekret HMAC-SHA256; pusty = brak drugiej warstwy (produkcja wymaga) |
| `EDGE_BOOTH_HMAC_WINDOW_S` | okno podpisu (domyślnie 300 s) |
| `EDGE_BOOTH_MAX_TRANSCRIPT_CHARS` | limit transkryptu (domyślnie 2000) |
| `EDGE_BOOTH_ANSWER_MODE` | `llm` (domyślnie) albo `extractive` |
| `EDGE_BOOTH_RERANK` | `1` włącza opcjonalny reranking tym samym modelem |
| `EDGE_NVIDIA_BASE_URL`, `NVIDIA_API_KEY` | NIM: adres i klucz (tylko env) |
| `EDGE_OLLAMA_URL` | lokalna Ollama (OpenAI-compatible) |
| `EDGE_WHISPER_URL` | lokalny whisper-server |

Uwierzytelnianie: token usługowy z zakresem `booth` + HMAC
(`X-Versus-Timestamp`, `X-Versus-Signature` = hex HMAC-SHA256 z
`„<timestamp>.” + raw body`), z blokadą powtórzonego podpisu. Alternatywa
wdrożeniowa: mTLS na proxy (Caddy/nginx); w tym PR opisana, nie wdrożona.

## Prywatność i logi

- Audio i transkrypt są przetwarzane w pamięci i **nie są zapisywane**.
- `usage_log` ma tylko: aplikację, model, czas, 0 tokenów, wynik, ms.
- Log aplikacji: **skrót SHA-256 `callId`** (nie surowy identyfikator), wynik,
  czas, długość odpowiedzi, liczba cytatów — bez treści.
- Błędy w odpowiedzi mają stały komunikat z mapy kodów, nie `str(exception)`.
- PII jest maskowane przed modelem i w odpowiedzi; kanarki `INJECTED-*` blokowane.
- NIM: dane wychodzą do podmiotu przetwarzającego; patrz ryzyko wyżej.

## Pomiar lokalny (nie Acer)

`eval/booth_eval.py` na prawdziwym korpusie ePapug (read-only), tryb ekstrakcyjny,
30 pytań + 5 odmów:

| Miara | Wynik |
| --- | ---: |
| Trafność top-1 | 23/30 (76,7%) |
| Trafność top-3 | 29/30 (96,7%) |
| Zgodność cytatów | 30/30 |
| Odmowy bez źródła | 5/5 (100%) |
| p50 / p95 pipeline | 1,4 / 2,8 ms |
| p50 / p95 endpointu HTTP | 9,3 / 12,0 ms |
| Długość odpowiedzi (mediana) | 719 znaków |

To pomiar na komputerze deweloperskim (Windows, CPU), **nie na Acerze** i nie
z modelem językowym. Nie zmierzono Bielika ani whispera na docelowym sprzęcie;
obowiązują szacunki i wymagania z sekcji „Acer a modele lokalne”.

## Ograniczenia i różnice względem kontraktu ePapug

- ePapug `main` nie ma jeszcze `openapi/versus-booth.yaml`; kształt z zadania.
- `public/corpus` nie zawiera `procedures/`; loader obsłuży `procedures/*.json`,
  ale obecnie kandydaci to artykuły.
- Odpowiedź jest tekstem; TTS robi ePapug. Piper w Versus to nowa zależność i
  osobna decyzja właściciela.
- Brak nagrań prawdziwych osób; testy używają syntetycznych transkryptów i
  fikstury korpusu.
- Walidator sprawdza istnienie i dosłowność cytatu, nie pełny entailment parafrazy;
  dlatego odpowiedź jest krótka, każde zdanie ma cytat, a ePapug może zaproponować
  odczyt artykułu.
