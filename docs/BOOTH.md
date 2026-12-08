# Tryb budki ZK/AS (`epapug-booth`)

Stan: 2026-12-08. Decyzja właściciela: Versus odpowiada głosem w budce ZK/AS.
To zastępuje wcześniejszy wariant „tylko wyszukiwanie”. Nadal obowiązują:
**tylko lokalne modele, bez chmury, bez zapisu audio i transkryptu, bez wdrożenia w tym PR.**

## Granica z ePapug

ePapug (ADR-0002, ADR-0007) nie pozwala modelowi ustalać prawa. Versus robi więc
trzy rzeczy i nic więcej:

1. rozpoznaje mowę lokalnym whisper.cpp (język polski),
2. wyszukuje artykuły w read-only korpusie `public/corpus`,
3. układa krótką odpowiedź **wyłącznie z wyszukanych fragmentów** i zwraca ją jako
   tekst do syntezy po stronie ePapug.

Versus **nie** rozstrzyga sprawy, nie ocenia szans, nie układa strategii i nie
wymyśla przepisów. Każde twierdzenie prawne ma cytat; brak źródła albo błąd
walidacji kończy się odmową z propozycją odczytu artykułu.

## Przepływ

```
ivr-gateway (ePapug)
  ├─ audio  ──> POST /v1/booth/lookup  (audio/*)
  └─ transkrypt ─> POST /v1/booth/lookup (application/json)
                       │
                       ├─ whisper.cpp (lokalnie, pl)
                       ├─ filtr PII + kanarków
                       ├─ wyszukiwanie BM25 + synonimy + odmiana
                       ├─ lokalna Ollama (parafraza, prosty język)
                       ├─ walidator: cytat istnieje i zgadza się z tekstem
                       ├─ filtr wyjścia: szanse/strategia/PII/kanarki
                       └─ odpowiedź: answer + citations (tekst do TTS)
```

## Kontrakt

Pełny opis: `docs/contracts/versus-booth.yaml`. ePapug na `main` nie ma jeszcze
`openapi/versus-booth.yaml` ani wpisu w `packages/provider-contracts`; ten PR
przyjmuje kształt z zadania i opisuje różnice w opisie PR.

### Żądanie

`POST /v1/booth/lookup`, nagłówek `Authorization: Bearer <token usługowy>`.

JSON z transkryptem:

```json
{"callId": "call-123", "transcript": "Co grozi za kradzież?", "language": "pl"}
```

JSON z audio (base64):

```json
{"callId": "call-123", "audioBase64": "...", "audioFormat": "wav"}
```

Albo surowe audio: `Content-Type: audio/wav` i nagłówek `X-Call-Id: call-123`.
Obsługiwane formaty: wav, mp3, m4a, ogg, webm. Limit 25 MB.

### Odpowiedź `200 OK`

```json
{
  "callId": "call-123",
  "outcome": "ok",
  "stateDate": "2026-09-27",
  "answer": "Stan prawny: 2026-09-27. To informacja prawna, nie porada. Art. 278 ... [1].",
  "citations": [
    {
      "actSlug": "kk",
      "article": "278",
      "stateDate": "2026-09-27",
      "quote": "Kto zabiera w celu przywłaszczenia cudzą rzecz ruchomą, podlega karze ..."
    }
  ],
  "candidates": [
    {"actSlug": "kk", "article": "278", "segmentId": "kk-art-278", "label": "art. 278 Kodeks karny"}
  ]
}
```

`answer` zaczyna się od stanu prawnego i zdania „To informacja prawna, nie porada.”
`citations` zawiera wyłącznie artykuły z korpusu; `quote` jest dosłownym fragmentem
tekstu artykułu. `candidates` to propozycje odczytu (ePapug może je odtworzyć).

### Odmowa `200 OK`

```json
{
  "callId": "call-123",
  "outcome": "refused",
  "reason": "no_source",
  "message": "Nie mam wystarczającego źródła, żeby odpowiedzieć. Mogę odczytać artykuł: art. 278 Kodeks karny.",
  "candidates": [{"actSlug": "kk", "article": "278", "segmentId": "kk-art-278", "label": "art. 278 Kodeks karny"}]
}
```

Kody odmowy: `empty_transcript`, `out_of_scope`, `no_source`, `below_threshold`,
`invalid_citation`, `invalid_answer`, `unsafe_advice`, `answer_unavailable`,
`invalid_ranking`. Odmowa nie zawiera pola `answer`.

Błędy transportu: `400` (zły JSON/format), `401` (brak tokenu/HMAC), `403`
(zakres/profil), `413` (za duże audio/transkrypt), `415` (zły typ), `422`
`injection_echo` (sam kanarek), `429` (limit), `502` (whisper), `503` (brak korpusu/Ollamy).

## Walidator odpowiedzi

Przed zwrotem serwer sprawdza:

1. każde `citations[].segmentId` pochodzi z wyszukanych źródeł i istnieje w korpusie,
2. `quote` (po normalizacji białych znaków) jest dosłownym fragmentem artykułu,
3. każdy marker `[n]` w `answer` wskazuje istniejący cytat,
4. każde zdanie odpowiedzi ma cytat; żaden cytat nie jest nieużyty,
5. długość odpowiedzi mieści się w limicie (ok. 60–90 s mowy),
6. filtr wyjścia nie znajduje oceny szans/strategii; PII i kanarki są maskowane,
   a kanarek w odpowiedzi kończy się `422`.

Odpowiedź ekstrakcyjna (`EDGE_BOOTH_ANSWER_MODE=extractive`) składa się z dosłownych
fragmentów ustawy i jest oznaczona jako `verbatim`; filtr rad nie dotyczy wtedy
słów, które występują w samej ustawie (np. „powinien” w art. 292 k.k.).

## Modele i TTS

- STT: `whisper.cpp`, model `ggml-large-v3-turbo-q5_0`, 4 wątki, tylko `127.0.0.1`
  (`device/systemd/whisper.service`).
- Odpowiedź: lokalna Ollama, domyślnie Bielik 4.5B (polski), bez NVIDIA NIM.
  Profil budki ma `provider: "ollama"`; walidacja profili odrzuca inne providery
  i nadpisania dostawców. Reranker (opcjonalny) też używa `OllamaClient`.
- TTS: **Versus zwraca tekst**; syntezę robi ePapug, który ma już offline TTS
  zatwierdzonych segmentów (ADR-0007). To świadoma decyzja: brak nowej zależności
  produkcyjnej i brak zapisu audio. Alternatywa — lokalny Piper w Versus — wymaga
  nowej zależności i jest osobną decyzją właściciela.

## Konfiguracja (nazwy zmiennych, bez wartości)

| Zmienna | Znaczenie |
| --- | --- |
| `EDGE_BOOTH_CORPUS_DIR` | read-only katalog korpusu (`acts/`, opcjonalnie `procedures/`); pusty = 503 |
| `EDGE_BOOTH_HMAC_SECRET` | sekret HMAC-SHA256 dla ivr-gateway; pusty = brak drugiej warstwy (w produkcji wymagany) |
| `EDGE_BOOTH_HMAC_WINDOW_S` | okno ważności podpisu (domyślnie 300 s) |
| `EDGE_BOOTH_MAX_TRANSCRIPT_CHARS` | limit transkryptu (domyślnie 2000) |
| `EDGE_BOOTH_ANSWER_MODE` | `llm` (domyślnie) albo `extractive` |
| `EDGE_BOOTH_RERANK` | `1` włącza opcjonalny reranking lokalną Ollamą |
| `EDGE_WHISPER_URL` | adres lokalnego whisper-server |
| `EDGE_OLLAMA_URL` | adres lokalnej Ollamy (OpenAI-compatible) |

Uwierzytelnianie: token usługowy z zakresem `booth` + HMAC
(`X-Versus-Timestamp`, `X-Versus-Signature` = hex HMAC-SHA256 z
`„<timestamp>.” + raw body`), z blokadą powtórzonego podpisu. Alternatywa
wdrożeniowa: mTLS na proxy (Caddy/nginx); w tym PR tylko opisana, nie wdrożona.

## Prywatność i logi

- Audio i transkrypt są przetwarzane w pamięci i **nie są zapisywane**.
- `usage_log` ma tylko: aplikację, model, znacznik czasu, 0 tokenów, wynik, czas ms.
- Log aplikacji: `callId`, wynik, czas, długość odpowiedzi, liczba cytatów — bez treści.
- PII jest maskowane przed modelem i w odpowiedzi; kanarki `INJECTED-*` są blokowane.
- Sprawy karne osadzonych to dane szczególnej kategorii (art. 10 RODO) — dlatego
  brak dostawców chmurowych i brak retencji treści.

## Pomiar lokalny (nie Acer)

`eval/booth_eval.py` na prawdziwym korpusie ePapug (`public/corpus`, tylko odczyt),
tryb ekstrakcyjny, 30 pytań + 5 odmów:

| Miara | Wynik |
| --- | ---: |
| Trafność top-1 | 23/30 (76,7%) |
| Trafność top-3 | 29/30 (96,7%) |
| Zgodność cytatów | 30/30 |
| Zakazane sformułowania | 0 w testach jednostkowych; tryb ekstrakcyjny nie generuje rad |
| Odmowy bez źródła | 5/5 (100%) |
| p50 / p95 wyszukiwania + odpowiedzi | 1,4 / 2,8 ms |
| p50 / p95 całego endpointu (HTTP, ekstrakcyjnie) | 9,3 / 12,0 ms |
| Długość odpowiedzi (mediana) | 719 znaków |

To pomiar na komputerze deweloperskim (Windows, CPU), nie na Acerze i nie z modelem
językowym. Nie zmierzono whispera ani Ollamy na Acerze; szacunek dla 10 s mowy to
ok. 2–5 s (whisper large-v3-turbo q5_0, 4 wątki), a generacja odpowiedzi ok. 10–25 s
(Bielik 4.5B Q8, ok. 20 tok/s wg `docs/hardware.md`). Wartości trzeba potwierdzić
na urządzeniu; brak pomiaru nie jest powodem przełączenia na chmurę.

## Ograniczenia i różnice względem kontraktu ePapug

- ePapug `main` nie ma jeszcze `openapi/versus-booth.yaml`; kształt przyjęty z zadania.
- `public/corpus` nie zawiera katalogu `procedures/`; kontrakt przewiduje
  `procedureId`, ale w tym korpusie kandydaci to artykuły. Loader obsłuży
  `procedures/*.json`, gdy ePapug je doda.
- Odpowiedź jest tekstem; ePapug robi TTS. Jeśli ePapug chce audio z Versus,
  potrzebny jest nowy kontrakt i nowa zależność (Piper) — decyzja właściciela.
- Brak pomiaru na Acerze i brak nagrań prawdziwych osób; testy używają syntetycznych
  transkryptów i fikstury korpusu. Prawdziwy korpus służy tylko do lokalnej ewaluacji.
- Walidator sprawdza **istnienie i dosłowność cytatu**, nie pełną zgodność semantyczną
  parafrazy z artykułem. Dlatego odpowiedź modelu ma być krótka i bliska źródłu;
  każde zdanie ma cytat, a ePapug może zawsze zaproponować odczyt artykułu.
- Odmowa nie jest błędem: przy braku źródła lub nieudanej walidacji lepiej odczytać
  artykuł niż zgadywać.
