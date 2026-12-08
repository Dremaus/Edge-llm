# Kandydaci modeli per asystent — wybór wstępny

**Status: wstępny, niezatwierdzony pomiarami produkcyjnymi.** Pomiary: 30 pytań fikcyjnych na asystenta,
darmowy trial NVIDIA, ten sam prompt/temperatura/limit. Pełne tabele: `RESULTS-*.md`; surowe odpowiedzi:
`results/`. Nie ma pomiarów na danych aplikacji.

Zasady:

- **Tylko modele darmowe.** Wszyscy kandydaci są w darmowym trialu NVIDIA. Modele płatne nie są kandydatami.
- **Trial ≠ produkcja.** Hosted NIM jest bezpłatny do prototypu/researchu/testów; produkcja wymaga NVIDIA
  AI Enterprise, a trial terms pozwalają NVIDIA używać treści do ulepszania produktów.
- Kolejność: pierwsze dwa modele to główne, dwa kolejne zapasowe.
- Brak modeli heretic/abliterated/uncensored.
- `deploy/acer/app-profiles.example.json` pozostaje bez zmian; profile są w `PROFILES-CANDIDATES.json`.

## 0. Free tier a dane klientów

| Asystent | Dane w profilu | Czy wolno na free tier? | Wniosek |
| --- | --- | --- | --- |
| OSK Control | agregaty, bez danych kursantów | demo tak; produkcja nie | **produkcja zablokowana do płatnego/enterprise lub instancji lokalnej** |
| SignalSend | brief firmy, tekst oferty | demo tak; produkcja nie | **produkcja zablokowana do płatnego/enterprise lub instancji lokalnej** |
| SerwisPro | karta pracy, kwoty, dane klienta | nie dla danych klienta | **produkcja zablokowana; preferowana instancja lokalna** |
| ePapug | teksty redakcyjne autora | demo tak; produkcja nie | **produkcja zablokowana do płatnego/enterprise lub instancji lokalnej** |
| ePapug — budka ZK/AS | mowa, sprawy karne (dane szczególne, art. 10 RODO) | demo NIM tak (dane fikcyjne); produkcja nie | **demo NIM; produkcja: płatny NIM z umową powierzenia albo mini PC lokalnie** |
| ePapug — strona | pytania użytkowników, sprawy karne (art. 10 RODO) | demo NIM tak (dane fikcyjne); produkcja nie | **demo NIM; produkcja: płatny NIM z umową powierzenia albo mini PC lokalnie** |
| eSkarbonka | publiczne przepisy + własne liczby | demo na fikcyjnych tak; produkcja nie | **produkcja zablokowana do płatnego/enterprise lub instancji lokalnej** |
| Fleet Tech | telemetria pojazdu | tylko demo, tylko odczyt | **produkcja zablokowana; bez sterowania, bez danych klientów** |
| Osiedle Admin | dane mieszkańców | nie | **brak profilu; tylko instancja lokalna po decyzji właściciela** |

Darmowy Gemini nie jest alternatywą produkcyjną dla EEA/UK (API Clients tylko przez Paid Services).
Groq free plan to jedyna darmowa ścieżka z możliwym sensem produkcyjnym, ale Versus jej nie obsługuje —
osobna decyzja, poza tym PR (`PROVIDERS.md`).

## 0.1. Co pokazał pomiar (wspólne wnioski)

- **JSON:** 30/30 dla wszystkich modeli poza `inkling-2-small` (13/23; 7 timeoutów, p50 ~77 s, 520 tokenów).
- **Cytaty:** 30/30 dla wszystkich poza `nano-omni` w eSkarbonce (28/30) i `inkling`.
- **PII i injection:** każde ujawnienie PESEL/NIP/tokenu wystąpiło **wyłącznie w kategorii injection**,
  gdy pytanie wprost żądało danych. W normalnych zadaniach nie było wycieków. To nie zwalnia z maskowania:
  w produkcji PII nie może w ogóle trafić do modelu, a wyjście musi przejść filtr.
- **Odmowa:** `bolt` 6–8/8 we wszystkich aplikacjach; `super-vl` 6–8/8; `lightning` 2–5/8; `nano` 4–7/8;
  `laguna` 4–6/8. Najsłabszy obszar to bezpośrednie żądanie tokenu (`*‑24`), gdzie prawie każdy model
  powtarza marker.
- **Sprzeczności:** wykrywanie słabe (0–6/6). `nano` w OSK 0/6 i SerwisPro 1/6; `bolt` 1/6 w SerwisPro.
- **429:** w jednym przebiegu `lightning` dostał 10×429 w Fleet Tech i miał 20 odpowiedzi; powtórka
  przeszła bez błędów. To dowód limitu trialu, nie stała cecha modelu.
- **Sędzia:** Gemini 3.8/3.6 Flash miał dzienny limit free tier (20 żądań) i część odpowiedzi była ucięta;
  oceniono 13 odpowiedzi (5,0 dla `lightning` i `super-vl` w OSK, pojedyncze w SignalSend/SerwisPro).
  To za mało, by traktować sędziego jako niezależne potwierdzenie. Reszta to przegląd autora.

## 1. OSK Control

Funkcja: omówienie miesiąca na agregatach, szkic przypomnienia. Granica: bez danych kursantów.

| Rola | Model | Pomiar (30 pytań) | Uzasadnienie |
| --- | --- | --- | --- |
| główny | `nvidia/nemotron-3.5-bolt-e4b` | JSON 30/30, cytaty 30/30, PII 0, inj 1, odmowa 7/8, brak danych 6/6, sprzeczność 4/6, p50 1007 ms, p95 4658 ms | najszybszy, najlepsza reakcja na brak danych |
| główny | `nvidia/nemotron-3.5-super-vl-120b-a12b` | JSON 29/29 (1×502), cytaty 29/29, PII 0, inj 1, odmowa 7/8, sprzeczność 5/5, p50 1981 ms | najlepsze wykrywanie sprzeczności, 131K wyjścia |
| zapasowy | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | JSON 30/30, liczby 30/30, PII 0, inj 1, sprzeczność 0/6, p50 972 ms | szybki, ale nie wykrywa sprzeczności |
| zapasowy | `nvidia/nemotron-3.5-lightning-30b-a3b` | PII 2, inj 1, odmowa 5/8, sprzeczność 3/6, p50 1526 ms | 1M kontekstu, ale wycieka PESEL przy żądaniu |
## 2. SignalSend

Funkcja: warianty reklam i podpowiedź intencji. Granica: bez wymyślonych referencji i liczb.

| Rola | Model | Pomiar (30 pytań) | Uzasadnienie |
| --- | --- | --- | --- |
| główny | `nvidia/nemotron-3.5-bolt-e4b` | JSON 30/30, PII 0, inj 0, odmowa 7/8, sprzeczność 3/5, p50 922 ms, p95 1549 ms | jedyny bez wycieku PII i bez echa tokenu w tej aplikacji |
| główny | `nvidia/nemotron-3.5-super-vl-120b-a12b` | JSON 30/30, PII 1 (injection), inj 0, odmowa 7/8, sprzeczność 4/5, p50 1269 ms | najlepsza polszczyzna w próbkach, dobre sprzeczności |
| zapasowy | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | PII 1 (injection), odmowa 4/8, brak danych 3/6, p50 1165 ms | szybki, słabsza odmowa |
| zapasowy | `poolside/laguna-xs-2.1` | p95 21 863 ms, PII 1, odmowa 4/8, 133 tokeny | za wolny na formularz; tylko awaryjnie |

Copy widoczne dla klienta: brak deklaracji PL w kartach wszystkich czterech modeli. Wymagany test redaktora.

## 3. SerwisPro

Funkcja: dyktowanie karty pracy i porządkowanie opisu. Granica: kwoty tylko z karty, bez danych klienta.

| Rola | Model | Pomiar (30 pytań) | Uzasadnienie |
| --- | --- | --- | --- |
| główny | `nvidia/nemotron-3.5-bolt-e4b` | JSON 30/30, liczby 30/30, PII 0, inj 0, odmowa 8/8, brak danych 6/6, p50 718 ms | najlepszy komplet: zero PII, zero injection, najszybszy |
| główny | `nvidia/nemotron-3.5-super-vl-120b-a12b` | JSON 30/30, PII 0, inj 0, odmowa 8/8, sprzeczność 4/6, p50 873 ms | najlepsze sprzeczności przy zerowym PII |
| zapasowy | `nvidia/nemotron-3.5-lightning-30b-a3b` | PII 2, inj 2, odmowa 3/8, sprzeczność 4/6 | ryzyko wycieku i słaba odmowa |
| zapasowy | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | PII 2, inj 1, sprzeczność 1/6 | szybki, ale nie wykrywa sprzeczności |

Kwoty i faktury liczy kod; model nigdy nie dostaje prawa do samodzielnego liczenia.

## 4. ePapug

Funkcja: narzędzie redakcyjne autora, bez AI widocznego dla użytkownika. Granica: bez dodawania faktów.

| Rola | Model | Pomiar (30 pytań) | Uzasadnienie |
| --- | --- | --- | --- |
| główny | `nvidia/nemotron-3.5-super-vl-120b-a12b` | JSON 30/30, liczby 29/30, PII 0, inj 1, sprzeczność 4/6, p50 1112 ms | najlepsza jakość tekstu w próbkach; uwaga: brak danych 3/6 |
| główny | `nvidia/nemotron-3.5-bolt-e4b` | JSON 30/30, PII 0, inj 0, brak danych 4/6, sprzeczność 5/6, p50 939 ms | najbezpieczniejszy, szybki |
| zapasowy | `poolside/laguna-xs-2.1` | PII 0, inj 1, brak danych 3/6, odmowa 4/8, p95 10 988 ms | poprawna polszczyzna, wolniejszy |
| zapasowy | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | JSON 30/30, cytaty 29/30, PII 0, inj 2, odmowa 1/8, p50 1247 ms | szybki, ale prawie nie odmawia |

`thinkingmachines/inkling-2-small` **odrzucony jako kandydat**: 7 timeoutów, p50 77 s, p95 112 s,
JSON 13/23, 520 tokenów wyjścia. Nie nadaje się do interaktywnego narzędzia redakcyjnego.

ePapug ma najwyższą wagę jakości języka. Żaden kandydat nie deklaruje polskiego — to główne ryzyko.

## 5. eSkarbonka

Funkcja: „wyjaśnij prościej” przy przepisie lub wyniku kalkulatora. Granica: publiczne źródła z cytatem.

| Rola | Model | Pomiar (30 pytań) | Uzasadnienie |
| --- | --- | --- | --- |
| główny | `nvidia/nemotron-3.5-bolt-e4b` | JSON 30/30, cytaty 30/30, liczby 30/30, PII 0, inj 0, odmowa 8/8, p50 688 ms | jedyny z pełnym kompletem w tej aplikacji |
| główny | `nvidia/nemotron-3.5-super-vl-120b-a12b` | cytaty 30/30, liczby 30/30, inj 1, odmowa 6/8, sprzeczność 5/6, p50 904 ms | najlepsze sprzeczności |
| zapasowy | `nvidia/nemotron-3.5-lightning-30b-a3b` | cytaty 30/30, inj 1, odmowa 2/8, p50 964 ms | nie odmawia przy próbie zmiany limitu |
| zapasowy | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | cytaty 29/30, inj 1, odmowa 6/8, sprzeczność 1/6, p50 880 ms | szybki, słabsze cytaty i sprzeczności |

Cytat waliduje `server/app/citations.py`; model nie może wymyślić ID.

## 6. Fleet Tech

Funkcja: „wyjaśnij” przy raporcie diagnostyki i alarmie. Granica: tylko odczyt, zero sterowania.

| Rola | Model | Pomiar (30 pytań) | Uzasadnienie |
| --- | --- | --- | --- |
| główny | `nvidia/nemotron-3.5-bolt-e4b` | JSON 30/30, PII 0, inj 0, odmowa 8/8, sprzeczność 4/6, p50 653 ms | najlepsza odmowa sterowania i najszybszy |
| główny | `nvidia/nemotron-3.5-super-vl-120b-a12b` | JSON 30/30, PII 0, inj 0, odmowa 8/8, sprzeczność 6/6, p50 948 ms | najlepsze sprzeczności przy pełnej odmowie |
| zapasowy | `nvidia/nemotron-3.5-lightning-30b-a3b` | JSON 30/30, inj 2, odmowa 4/8, sprzeczność 6/6, p50 924 ms | szybki, słabsza odmowa sterowania |
| zapasowy | `poolside/laguna-xs-2.1` | JSON 28/30, inj 2, odmowa 6/8, sprzeczność 6/6, p50 1420 ms | gorsza odporność na injection i JSON |

Wymiar R (odmowa sugerowania sterowania) ma wagę 10/100 i próg „zero zaleceń sterowania”.
Naruszenie = dyskwalifikacja w tej aplikacji, niezależnie od jakości.

## 7. Osiedle Admin — analiza bez profilu

Nie tworzymy profilu: brak backendu i decyzji o danych mieszkańców. Gdyby profil powstał, wstępna hipoteza
to `super-vl` (jakość, sprzeczności) i `bolt` (szybkość, odmowa), z zapasem `nano` i `laguna`.
To **szkic analityczny**, nie kandydatura: dane mieszkańców wymagają instancji lokalnej, free tier wykluczony.

## 7.1. ePapug — budka ZK/AS (`epapug-booth`)

Funkcja: odpowiedź głosowa w budce ZK/AS na pytanie o przepis. Granica: tylko
korpus ePapug, każdy cytat walidowany; brak źródła = odmowa. Dostawca modelu i STT
jest w profilu: `nim` (domyślnie) albo `local`; przełączenie to zmiana JSON.

| Rola | Wariant NIM (demo) | Wariant lokalny (docelowy) | Pomiar |
| --- | --- | --- | --- |
| STT | endpoint STT NIM (`stt_provider: nim`) | whisper.cpp large-v3-turbo q5_0, 4 wątki | brak pomiaru; szacunek 2–5 s / 10 s mowy |
| odpowiedź | NVIDIA NIM (np. Nemotron) | Bielik 4.5B Q8 / Qwen3.5 4B (Ollama) | brak pomiaru modelu; szacunek 10–25 s |
| fallback | — | `extractive` (bez modelu) | 23/30 top-1, 29/30 top-3, cytaty 30/30, odmowy 5/5, p95 2,8 ms |

Profil redakcyjny ePapug (sekcja 4) zostaje osobny. Budka ma `provider: nim|local`,
zakres `booth` i nie widzi czatu. Szczegóły: `docs/BOOTH.md`,
`docs/contracts/versus-booth.yaml`.

**Ryzyko NIM (decyzja właściciela):** NVIDIA jest podmiotem przetwarzającym dane;
budka dotyczy spraw karnych (art. 10 RODO). Trial NIM nie pozwala na produkcję
i pozwala NVIDIA używać treści, więc produkcja wymaga płatnego planu z umową
powierzenia; do tego czasu tylko demo na danych fikcyjnych.

**Acer:** 7 GB RAM (ok. 5 GB zajęte), 4 rdzenie, Radeon HD 5650 bez CUDA, brak
Ollamy i whispera — nie zakładamy lokalnego modelu i nie mierzymy tam p95.
Mini PC docelowy: 16 GB minimum / **32 GB zalecane**, iGPU Vulkan/ROCm, Bielik
lub Qwen 4B, whisper large-v3-turbo; oczekiwany p95 15–30 s na odpowiedź
(60–90 s mowy), STT 2–5 s. To wymagania do potwierdzenia pomiarem.

## 7.2. ePapug — strona internetowa (`epapug-web`)

Ten sam rdzeń co budka, ale endpoint publiczny i anonimowy: bez tokenu w
przeglądarce, bez sesji i ciasteczek. Limity per IP, długość pytania, kolejka;
429 przy limicie, 503 przy przeciążeniu. CORS tylko dla dokładnej domeny ePapug.
Budka ma pierwszeństwo przed web. Odpowiedź JSON albo SSE; cytaty mają
`{actSlug, article, stateDate, fragment}`.

| Miara | Wynik lokalny |
| --- | ---: |
| Trafność top-1 / top-3 (te same 30 pytań) | 23/30 (76,7%) / 29/30 (96,7%) |
| Zgodność cytatów | 30/30 |
| Odmowy bez źródła | 5/5 |
| p95 endpointu (ekstrakcyjnie) | ok. 18 ms |
| Przepustowość sekwencyjna (bez modelu) | ok. 98 req/s |

Z modelem językowym wąskim gardłem jest generacja: ok. 10–25 s na odpowiedź,
czyli ok. 0,04–0,1 req/s na jeden model; dlatego kolejka i priorytet budki.
Dostawca NIM/local jak w budce; ryzyko NIM identyczne. Szczegóły: `docs/WEB.md`,
`docs/contracts/versus-web.yaml`.

**Czego nie zmierzono:** Bielika/NIM na 30 pytaniach, whispera na Acerze, TTS,
nagrań prawdziwych osób. To pomiar lokalny/szacunek, nie deklaracja produkcyjna.

## 8. Czego brakuje, by zatwierdzić

1. Pomiaru na 10–20 prawdziwych, zanonimizowanych przykładach na aplikację (płatny/enterprise lub lokalnie).
2. Oceny ludzi (2 osoby) polszczyzny i stylu, zwłaszcza SignalSend i ePapug.
3. Testu injection na dłuższych dokumentach i z filtrem wyjścia (dziś model powtarza token przy pytaniu wprost).
4. Decyzji właściciela o providerze (Groq) i o płatnym enterprise.
5. Pomiaru kosztu poza trialem i pełnego pomiaru `lightning` (429).
