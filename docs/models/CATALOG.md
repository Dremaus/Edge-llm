# Katalog modeli — stan 2026-12-07

Źródło katalogu: `GET https://integrate.api.nvidia.com/v1/models` z kluczem właściciela (32 modele, odpowiedź 200)
oraz publiczny indeks `https://build.nvidia.com/models.md` i karty modeli. Pełna lista API jest dostępna; karty
publiczne pokrywają 12 z 14 znanych identyfikatorów czatowych — brak kart dla `google/gemma-3-12b-it`
i `google/gemma-3-4b-it` (404), mimo że oba ID są w `/v1/models`.

Zasady tego katalogu:

- **Nie uzupełniamy pól z pamięci.** Brak informacji w karcie = `brak danych`.
- **Polski** jest osobnym polem. Wpis „brak” oznacza, że karta nie wymienia polskiego w obsługiwanych językach;
  to nie dowodzi, że model nie zna polskiego — dowodzi braku deklaracji dostawcy.
- **Darmowy trial ≠ produkcja.** Hosted NIM jest bezpłatny do prototypowania, researchu i testów. Produkcja
  wymaga NVIDIA AI Enterprise; trial terms pozwalają NVIDIA używać treści do ulepszania produktów.
- **Status pomiaru** odnosi się do testu z `eval/run_profiles.py` (ten sam prompt, temperatura 0,2, `max_tokens` 700,
  `enable_thinking=false`). Pełne wyniki: `docs/models/RESULTS-*.md`.

## 1. Modele czatowe (kandydaci)

| ID | Dostawca | Kontekst | Limit wyjścia | Polski | Licencja | Reasoning | JSON | Tools | Vision | Audio | Trial | Pomiar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `nvidia/nemotron-3.5-bolt-e4b` | NVIDIA | 65 536 | 65 536 | brak (EN, ES, FR, DE, IT, JA) | OpenMDW-1.1 + Apache-2.0 (info dodatkowa) | tak | tak | tak | nie | nie | darmowy | zmierzony |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | NVIDIA | 1 048 576 | 32 768 | brak (EN, ES, FR, DE, IT, JA) | OpenMDW-1.1 | tak | tak | tak | nie | nie | darmowy | zmierzony |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | NVIDIA | 262 144 (karta: do 1M) | 131 072 | brak danych | OpenMDW-1.1 | tak | tak | tak | tak | nie | darmowy | zmierzony |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | NVIDIA | 262 144 | 65 536 | brak („English only”) | NVIDIA Open Model Agreement | tak | nie | tak | tak | tak | darmowy | zmierzony |
| `poolside/laguna-xs-2.1` | Poolside | 262 144 | 16 384 | brak danych | OpenMDW-1.1 | tak | nie | tak | nie | nie | darmowy | zmierzony |
| `thinkingmachines/inkling-2-small` | Thinking Machines | 1 048 576 | 131 072 | brak danych („general multilingual”) | Apache-2.0 | tak | tak | tak | tak | nie | darmowy | zmierzony (wolny) |
| `nvidia/nemotron-3-ultra-550b-a55b` | NVIDIA | 1 048 576 | 32 768 | brak (lista bez PL) | OpenMDW-1.1 | tak | nie | tak | nie | nie | darmowy | sonda: timeout >240 s |
| `mistralai/mistral-large-4-1t-a52b` | Mistral AI | 262 144 (karta: 1M łącznie) | 262 144 | deklaracja 160+ języków, w tym wszystkie urzędowe UE | własnościowa; trial, MaaS wymaga umowy | tak | tak | tak | tak | nie | darmowy trial | sonda: 48–74 s, puste `content` przy 300 tok. |
| `moonshotai/kimi-k3.1-pro` | Moonshot AI | 1 048 576 | 65 536 | brak danych | Kimi K3.1 Pro License | tak | tak | tak | tak | nie | darmowy trial | sonda: HTTP 503 (overloaded) |
| `minimaxai/minimax-m3.1-flash` | MiniMax | 262 144 (karta: do 1M) | 65 536 | brak danych | MiniMax Community License | tak | tak | tak | tak | nie | darmowy trial | sonda: 78 s |
| `stepfun-ai/step-5-preview` | StepFun | 1 048 576 | 1 048 576 | brak danych | StepFun Model License 1.0 | tak | nie | tak | tak | nie | darmowy trial | sonda: 60 s |
| `z-ai/glm-5.3-flash` | Z.ai | 1 048 576 | brak danych (schema bez maksimum) | brak danych | MIT | tak | tak | tak | tak | nie | darmowy trial | sonda: timeout >120 s |
| `google/gemma-3-12b-it` | Google | brak danych | brak danych | brak danych | brak danych | brak danych | brak danych | brak danych | brak danych | brak danych | ID w API | **niedostępny: 404** |
| `google/gemma-3-4b-it` | Google | brak danych | brak danych | brak danych | brak danych | brak danych | brak danych | brak danych | brak danych | brak danych | ID w API | **niedostępny: 404** |

Uwagi do pomiaru:

- `google/gemma-3-12b-it` i `google/gemma-3-4b-it` są w `/v1/models`, ale wywołanie zwraca
  `404 Function ... not found for account`. Nie da się ich zmierzyć tym kluczem; karty publiczne też zwracają 404.
- `mistral-large-4`, `minimax`, `step`, `inkling` i `ultra` są zbyt wolne lub niestabilne dla interaktywnego
  asystenta na darmowym trialu (sondy 45–241 s na krótkim promptcie). To nie jest ocena jakości modelu.
- `kimi-k3.1-pro` zwrócił `503 router policy class "default" queue max_wait_ms limit reached` — limit kolejki
  darmowego trialu, nie błąd klucza.

## 2. Pozostałe modele z `/v1/models` (nie czatowe lub niekandydaci)

| ID | Typ / rola | Uwaga |
| --- | --- | --- |
| `bigcode/starcoder2-15b` | uzupełnianie kodu | nie dla asystentów tekstowych |
| `fastino/gliner2-pii` | detekcja PII | kandydat na warstwę maskowania, nie na model czatu |
| `google/gemma-3-12b-it`, `google/gemma-3-4b-it` | czat | 404 przy wywołaniu (patrz wyżej) |
| `nvidia/ai-synthetic-video-detector` | detekcja wideo AI | nie dotyczy |
| `nvidia/cosmos-reason2-8b` | rozumowanie fizyczne/wideo | nie dotyczy asystentów |
| `nvidia/embed-qa-4`, `nvidia/llama-3.2-nv-embedqa-1b-v1`, `nvidia/nemotron-3.5-embed-1b`, `nvidia/nemotron-3.5-embed-8b`, `nvidia/nv-embedqa-mistral-7b-v2`, `snowflake/arctic-embed-l` | embeddingi / RAG | nie model czatu |
| `nvidia/ising-calibration-1.5-31b` | VLM do kalibracji kwantowej | nie dotyczy |
| `nvidia/llama-3.1-nemoguard-8b-topic-control`, `nvidia/llama-3.1-nemotron-safety-guard-8b-v3`, `nvidia/nemotron-3.5-content-safety` | safety / moderacja | warstwa ochronna, nie asystent |
| `nvidia/llama-3.2-nemoretriever-1b-vlm-embed-v1`, `nvidia/nvclip` | retriever / VLM | nie dotyczy |
| `nvidia/riva-translate-4b-instruct-v2` | tłumaczenie | ewentualnie STT/tłumaczenie, nie czat |
| `perplexity-ai/pplx-decider-v1.3` | klasyfikator/decyzja | nie czat ogólny |
| `poolside/laguna-xs-2.1` | czat/kod | patrz tabela 1 |

## 3. Czego brakuje w katalogu

- **Polski nie jest zadeklarowany** w żadnej karcie modelu czatowego NVIDIA użytego w pomiarach. Jedyny wyjątek
  to ogólna deklaracja Mistral Large 4 (160+ języków, wszystkie urzędowe UE) — model odrzucony z powodu czasu
  odpowiedzi na trialu.
- **Brak karty publicznej** dla Gemma 3 12B/4B na build.nvidia.com; nie ma więc oficjalnego kontekstu, licencji
  ani limitu wyjścia do cytowania.
- **Brak modeli polskich** (Bielik, PLLuM) w katalogu NVIDIA. Dla polszczyzny trzeba either lokalnej instancji
  (Ollama + Bielik/PLLuM), either osobnego providera — poza zakresem tego PR.

## 4. Zasady wyboru modeli do profili

1. Tylko modele dostępne w darmowym trialu NVIDIA i faktycznie odpowiadające w sondzie.
2. Tylko modele, które nie przekraczają ~10 s na krótką odpowiedź (interaktywny asystent).
3. Żadnych modeli heretic/abliterated/uncensored.
4. Model musi przejść test kontraktu JSON i cytatów; inaczej zostaje kandydatem zapasowym, nie głównym.
5. Trial nie jest produkcją: profile z tego katalogu są **demo/prototypem** do decyzji właściciela.
