# Źródła — stan faktyczny

Cel zlecenia: 500 źródeł. **Zebrano 507 zweryfikowanych URL-i** (żądanie HTTP 200/202 w dniu 2026-12-07).
Nie uzupełnialiśmy liczby wymyślonymi adresami ani twierdzeniami.

Pełna lista: `docs/models/SOURCES.csv` (kolumny: URL, tytuł, data sprawdzenia, typ, co potwierdza, wiarygodność).
Partie: `SOURCES-BATCH-01.md` … `SOURCES-BATCH-05.md`. Zbieranie: `tools/research_sources.py`
(arXiv API + wskazana dokumentacja, deduplikacja po URL, kontrola HTTP).

## Skład

| Typ | Liczba |
| --- | --- |
| preprint (arXiv) | 406 |
| karta modelu | 20 |
| dokumentacja API | 17 |
| dokumentacja dostawcy | 11 |
| dokumentacja | 11 |
| standard | 8 |
| regulamin | 7 |
| benchmark niezależny | 6 |
| licencja | 5 |
| raport techniczny | 5 |
| leaderboard PL | 3 |
| katalog publiczny | 2 |
| cennik | 2 |
| pozostałe | 4 |
| **Razem** | **507** |

Wiarygodność: **A** — 93 źródła oficjalne (dostawca, licencja, regulamin, standard),
**B** — 413 preprintów i niezależnych benchmarków, **C** — 1 agregacja bez pełnej metodologii.

## Jakość, nie tylko liczba

- 406 wpisów to preprinty z arXiv. Twierdzenie każdego to **pierwsze zdanie abstraktu**
  (oznaczone „Abstrakt:”), a nie niezależna weryfikacja. To materiał do przeglądu, nie dowód.
- Każdy preprint ma wiarygodność **B** i status „jedno źródło”. Nie traktujemy go jako
  potwierdzenia bez drugiego, niezależnego źródła.
- 93 źródła **A** to dokumentacja, regulaminy i standardy użyte w decyzjach.
- Deduplikacja: 78 duplikatów pominiętych w pięciu partiach; 0 odrzuconych HTTP.

## Czego nie ma i dlaczego

- **Brak polskich leaderboardów dla nowych modeli NVIDIA.** Open PL LLM Leaderboard obejmuje modele otwarte
  i nie zawiera Nemotronów 3.x, Kimi K3.1, GLM-5.3 ani Mistral Large 4. PLCC i CPTUB również ich nie mają.
  Dlatego jakość polskiego tych modeli opieramy na własnym pomiarze (30 pytań fikcyjnych), nie na rankingu.
- **Brak oficjalnych kart Gemma 3 12B/4B na build.nvidia.com** (404), mimo obecności ID w `/v1/models`.
- **Brak cen** Gemini i Groq: cenników nie odczytywano w tym PR; w `PROVIDERS.md` jest „brak danych”
  i link do sprawdzenia.

## Twierdzenia z jednym źródłem (niepotwierdzone)

| Twierdzenie | Jedyne źródło | Status |
| --- | --- | --- |
| Mistral Large 4 obsługuje 160+ języków, w tym wszystkie urzędowe UE (czyli też polski) | karta Mistral/NVIDIA | **niepotwierdzone niezależnie**; brak pomiaru PL (model odrzucony przez czas odpowiedzi) |
| Trial NVIDIA pozwala dostawcy używać treści do ulepszania produktów | NVIDIA API Trial Terms | **potwierdzone tylko regulaminem**; wiążące dla decyzji o danych klientów |
| Free tier Gemini w EEA/UK tylko przez Paid Services | Gemini Additional Terms | **potwierdzone tylko regulaminem**; wymaga konsultacji prawnej przed wdrożeniem |
| Groq domyślnie nie retencjonuje inference, 30 dni przy abusie, ZDR do włączenia | strony Groq + informacja właściciela | **częściowo niepotwierdzone** — dokumentacja ZDR zwróciła 404 |
| Modele Nemotron 3.x nie deklarują polskiego | karty NVIDIA | **potwierdzone kartami**, ale nie dowodzi braku znajomości polskiego |
| Gemma 3 12B/4B są niedostępne na tym koncie | własna sonda 404 | **obserwacja z 2026-12-07**, może się zmienić |

## Źródła kluczowe (skrót)

- Katalog: `https://build.nvidia.com/models`, `https://build.nvidia.com/llms.txt`, `GET /v1/models`.
- Karty: Nemotron 3 Ultra/Super VL/Lightning/Bolt/Nano Omni, Mistral Large 4, Kimi K3.1 Pro, MiniMax M3.1 Flash,
  Step 5 Preview, Inkling 2 Small, GLM-5.3 Flash, Laguna XS 2.1 (+ API reference każdego).
- Regulaminy: NVIDIA API Trial Terms, NVIDIA Open Model Agreement, OpenMDW-1.1, Gemini Additional Terms,
  Groq Terms/Privacy, RODO.
- Polskie benchmarki: Open PL LLM Leaderboard, CPTU-Bench, PLCC (arXiv 2503.00995), Bielik v3
  (arXiv 2505.02550), PLLuM, raporty branżowe (aiedu.pl, codesota, theaggregate, llmbench.site, jelesnianski.com).
- Bezpieczeństwo: OWASP Top 10 dla LLM, arXiv 2302.12173 (prompt injection), arXiv 2306.05685 (LLM-as-judge).
