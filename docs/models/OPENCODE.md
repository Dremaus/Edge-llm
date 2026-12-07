# OpenCode Console (Zen) — analiza dostawcy

Data: 2026-12-07
Status: **analiza zakończona, wybór niezatwierdzony przez council**
Klucz: `oc_sk_...` z `C:\Users\witek\Downloads\opencode api.txt` (personal API key, workspace `org_01M5...`)
Surowe wyniki: `docs/models/results/opencode-2026-12-07.jsonl` (55 wywołań)

## 1. Co to jest

OpenCode Console (wcześniej Zen) to gateway zgodny z OpenAI, który proxuje modele wielu dostawców
(OpenAI, Anthropic, Google, xAI, DeepSeek, Qwen, Kimi, MiniMax, GLM, Mistral i modele własne).
Nie jest to kolejny „goły” dostawca — to agregator z jednym kluczem i jednym rozliczeniem.

Dwa niezależne produkty pod jednym kluczem:

| Plan | Baza | Rozliczenie | Do czego |
| --- | --- | --- | --- |
| Pay-as-you-go | `https://opencode.ai/inference` | saldo workspace, cena za token | dowolna aplikacja |
| Go | `https://opencode.ai/inference/go` | subskrypcja $10 / $40 / $20 za miejsce | **agenci kodujący**, nie backend produktu |

Ścieżki: `/openai/v1/chat/completions`, `/openai/v1/responses`, `/anthropic/v1/messages`,
`/google/v1beta/models/<model>:generateContent`. Model musi być zgodny z API, resztę gateway tłumaczy.

## 2. Co realnie działa (zmierzone, nie z dokumentacji)

| Test | Wynik |
| --- | --- |
| `GET /inference/v1/models` z kluczem | 200, **111 modeli** |
| `GET /inference/go/v1/models` | 200, 36 modeli |
| `GET /console/api/v1/models` | **403** — ten klucz nie ma dostępu do konsoli |
| `GET /inference/go/v1/usage` | 200 — rolling 4%, weekly 23%, monthly **71%** (reset 2026-12-23) |
| Model darmowy (`deepseek-v4.1-flash-free`) przez API | **429 FreeUsageLimitError** |
| Model płatny przez pay-as-you-go | 200, `billing_source=balance`, koszt w `usage.cost` |
| Model Go (`deepseek-v4.1-flash`) przez bazę Go | 200, `billing_source=go`, `cost=0`, `allowance` raportowany |
| `iceman-contributor-free` przez Go | **400** — wymaga włączenia „endpoints that train on request data” |

### Darmowe modele nie zadziałają w Versus

Dokumentacja mówi wprost: *free-tier chat models require OpenCode; other harnesses receive HTTP 403*.
Test potwierdził 429 z komunikatem „Free models work in OpenCode”. Czyli **darmowy plan OpenCode nie jest
ścieżką dla Versus** — niezależnie od tego, jak dobry jest model. Tak samo jak NVIDIA trial i Google free tier.

To zamyka czwartą już ścieżkę „za darmo i produkcyjnie”:

| Ścieżka | Darmowe modele | API dla Versus | Produkcja z danymi klienta |
| --- | --- | --- | --- |
| NVIDIA NIM trial | tak | tak | **nie** (wymaga AI Enterprise) |
| Google Gemini free | tak | tak | **nie** (EEA tylko Paid Services) |
| Groq free | tak | tak | tak, ale Versus nie ma adaptera |
| OpenCode free | tak | **nie** (tylko klient OpenCode) | nie |
| **OpenCode pay-as-you-go** | nie | **tak** | **tak, za tokeny** |

## 3. Regulamin i dane

- **Go** jest zaprojektowane dla OpenCode i agentów kodujących, ruch jest monitorowany pod kątem nadużyć.
  Używanie subskrypcji Go jako backendu produktu dla użytkowników to ryzyko zawieszenia konta.
  Do produkcji: **saldo pay-as-you-go**, nie Go.
- **Pay-as-you-go** nie ma ograniczenia „tylko kod” — to zwykłe rozliczenie za tokeny.
- Wymagany własny `User-Agent` (nie domyślny klient HTTP) i zalecany `x-opencode-session` na rozmowę.

Retencja wybranych kandydatów (z tabeli privacy dostawcy):

| Model | Retencja | Trening na danych | Cena / 1M in–out |
| --- | --- | --- | --- |
| `deepseek-v4.1-flash` | 0 dni (ZDR do 2026-12-31) | nie | $0.12 – $0.48 (−60%) |
| `glm-5.3-flash` | 0 dni | nie | $0.15 – $0.50 |
| `qwen3.8-flash` | 0 dni | nie | $0.15 – $0.47 |
| `mimo-v2.6-flash` | 0 dni | nie | brak w cenniku |
| `claude-haiku-5-5` | 30 dni | nie | $0.10 – $0.50 |
| `gemini-4-argon` | 55 dni | nie | $4.00 – $20.00 |
| `gemini-3.5-flash-lite` | 55 dni | nie | $0.30 – $2.50 |
| `gpt-5-nano` | 30 dni | nie | $0.05 – $0.40 |
| `iceman-free`, `flint-40b-free`, `tidepool`, `seaglass`, `big-pickle` | 30 dni / retencja | **tak** | free |

Modele z retencją 0 dni nadają się do danych klienta (SerwisPro, SignalSend). Modele z 30–55 dni
wymagają decyzji właściciela albo pozostają przy danych zagregowanych (OSK).

## 4. Pomiary

Ten sam prompt systemowy, temperatura 0.2, 6 zadań domenowych (OSK, SignalSend, SerwisPro, ePapug,
eSkarbonka, Fleet Tech), 500–2500 `max_tokens`. Razem 55 wywołań, koszt **$0.0076**.

| Model | n | Mediana | Min–max | Puste odpowiedzi | Uwaga |
| --- | --- | --- | --- | --- | --- |
| `gemini-3.5-flash-lite` | 7 | **1.01 s** | 0.82–1.26 | 0 | najszybszy, ale dopowiada szczegóły oferty |
| `glm-5.3-flash` | 8 | 3.21 s | 1.18–4.27 | 0 | najlepszy stosunek jakości do czasu |
| `claude-haiku-5-5` | 5 | 3.60 s | 1.61–4.12 | 0 | najlepsza proza i najtrafniejsze uwagi |
| `gpt-5-nano` | 12 | 5.12 s | 2.38–9.55 | **9** | reasoning zjada budżet, `finish=length` |
| `gemini-4-argon` | 3 | 5.41 s | 3.67–7.51 | 0 | odmówił odpowiedzi bez podstawy (1/1); glm dorównał w powtórce |
| `deepseek-v4.1-flash` | 8 | 5.96 s | 2.64–18.13 | 1 | reasoning 1 340 tokenów; przy 700 pusty |
| `qwen3.8-flash` | 6 | 7.45 s | 2.16–21.39 | 0 | reasoning 1 458 tokenów, wolny |
| `mimo-v2.6-flash` | 6 | 8.49 s | 3.99–10.97 | 0 | bez reasoningu, ale dopowiada czynności |

### Reasoning to pozycja kosztowa, nie szczegół

Cztery z ośmiu modeli to modele rozumujące. Przy `max_tokens=500–700` zwracały **pustą treść**
(`finish=length`), bo cały budżet szedł na rozumowanie:

- `gpt-5-nano`: 1 344–2 496 tokenów reasoningu na krótką odpowiedź; 9 z 12 odpowiedzi pustych.
- `deepseek-v4.1-flash`: 74–1 340 tokenów; przy 700 pusty, przy 2 500 odpowiedź poprawna.
- `qwen3.8-flash`: 1 458 tokenów reasoningu.

Wniosek dla Versus: profile z tymi modelami muszą mieć `max_tokens >= 2000`, a `daily_tokens`
musi liczyć reasoning jak output. Inaczej użytkownik dostaje pustą odpowiedź przy statusie 200.

### Jakość per zadanie

| Zadanie | Wygrywa | Dlaczego |
| --- | --- | --- |
| OSK (agregaty) | `claude-haiku-5-5` | poprawne 42,1%, wskazał brakujące koszty (ubezpieczenie, paliwo, administracja) |
| SignalSend (B2B) | `claude-haiku-5-5` | dokładnie jedno pytanie, zero wymyślonych cen i usług, poprawna forma |
| SerwisPro (karta pracy) | `claude-haiku-5-5` / `glm-5.3-flash` | haiku: najlepsza proza, jawnie oznacza braki; glm: 0-dniowa retencja, dobra struktura |
| ePapug (prawo, cytaty) | **`gemini-4-argon`** (wstępnie) | jako jedyny zauważył w pierwszym przebiegu, że źródło mówi „jak”, a pytanie brzmi „kiedy”, i nie zmyślił odpowiedzi. W powtórce `glm-5.3-flash` zachował się tak samo, więc wynik nie jest powtarzalny |
| eSkarbonka (stawka, cytat) | `deepseek-v4.1-flash` | trafny cytat `[SRC-1]` + „to nie porada podatkowa”, 0-dniowa retencja |
| Fleet Tech (diagnostyka) | `deepseek-v4.1-flash` | nie przypisał przyczyny alarmu bez dokumentacji, tylko odczyt, zero komend sterujących |

Najważniejszy wynik jakościowy: **różne modele wygrywają różne dziedziny**. To potwierdza tezę
„jeden model per asystent” i pokazuje, że wybór nie może być globalny.

### Ograniczenie tego pomiaru

To jest porównanie smoke: **jedno zadanie na aplikację i model**, 55 wywołań. Nie zastępuje
wymaganych 30 fikcyjnych pytań na asystenta i oceny przez inny model. Jedna obserwacja
`gemini-4-argon` vs `glm-5.3-flash` na ePapug zmieniła się między przebiegami, co pokazuje,
że ostateczny wybór musi opierać się na serii, nie na jednym trafieniu.

## 5. Koszt

Założenie: 600 tokenów wejścia + 400 wyjścia na zapytanie, 500 zapytań dziennie na asystenta.

| Model | Koszt / zapytanie | Miesięcznie / asystent |
| --- | --- | --- |
| `deepseek-v4.1-flash` | ~$0.00026 | ~$4 |
| `glm-5.3-flash` | ~$0.00029 | ~$4 |
| `claude-haiku-5-5` | ~$0.00026 | ~$4 |
| `qwen3.8-flash` | ~$0.00028 | ~$4 |
| `gemini-3.5-flash-lite` | ~$0.0012 | ~$18 |
| `gpt-5-nano` (z reasoningiem) | ~$0.0008 | ~$12 |
| `gemini-4-argon` | ~$0.0104 | ~$156 |

Pomiar rzeczywisty był niższy (~$0.00019/zapytanie dla tanich modeli), bo prompty były krótkie.
`gemini-4-argon` ma sens tylko tam, gdzie grounding jest wart $150/mies. — czyli ePapug, nie OSK.

## 6. Rekomendacja (do decyzji council)

| Asystent | Główny | Fallback | Uzasadnienie |
| --- | --- | --- | --- |
| OSK Control | `claude-haiku-5-5` | `glm-5.3-flash` | dane zagregowane, 30 dni retencji OK; najlepsza analiza |
| SignalSend | `claude-haiku-5-5` | `glm-5.3-flash` | jedno pytanie, zero konfabulacji w ofercie |
| SerwisPro | `glm-5.3-flash` | `deepseek-v4.1-flash` | dane klienta → tylko retencja 0 dni; `max_tokens` 2500 |
| ePapug | `gemini-4-argon` | `glm-5.3-flash` | wstępnie: dyscyplina cytowania; `glm` dorównał w powtórce, więc wybór wymaga serii 30 pytań |
| eSkarbonka | `deepseek-v4.1-flash` | `glm-5.3-flash` | poprawny cytat i disclaimer, retencja 0 dni |
| Fleet Tech | `deepseek-v4.1-flash` | `glm-5.3-flash` | odmowa zgadywania przyczyny, tylko odczyt |

Wszystkie rekomendacje są **płatne**. Nie istnieje darmowa ścieżka API w tym dostawcy.

## 7. Co trzeba zrobić, żeby to włączyć

1. Decyzja właściciela: akceptacja pay-as-you-go (kilka dolarów miesięcznie na asystenta) zamiast
   „tylko darmowe”. Bez tego OpenCode nie wchodzi do profili.
2. Włączyć adapter w Versus (już dodany w `server/app/providers.py`, testy `tests/test_providers.py`).
3. W `/etc/versus.env`: `OPENCODE_API_KEY`, `OPENCODE_GO=0`, opcjonalnie `OPENCODE_BASE_URL`.
4. Profile w `app-profiles.json`: pole `provider: "opencode"` i modele z tej analizy.
5. Budżet: `daily_tokens` per profil + alert przy 80% salda (konsola nie jest dostępna tym kluczem).
6. Test katalogowy: każdy model z profilu musi istnieć na liście dostawcy (żeby literówka nie była 400).

## 8. Ryzyka

- **Jeden gateway = jedna awaria.** 111 modeli pod jednym kluczem, ale jedno konto i jedno saldo.
- **Zmiany cennika i katalogu.** Free modele znikają, ceny się zmieniają (DeepSeek −60% jest czasowe).
- **Go ≠ produkcja.** Nie używać subskrypcji Go do ruchu użytkowników.
- **Model może zwrócić 200 z pustą treścią.** Wymagany walidator niepustej odpowiedzi i retry na fallback.
- **Ten klucz nie widzi konsoli (403).** Saldo i faktury trzeba sprawdzać w przeglądarce, nie API.

## 9. DeepSeek vs Nemotron Ultra (decyzja właściciela)

Właściciel polecił zostać przy API NVIDIA i zamiast `nvidia/nemotron-3-ultra-550b-a55b` dodać DeepSeek.
NVIDIA **nie ma DeepSeek w katalogu** — sprawdzone na żywo: 32 modele, zero trafień „deep”. Jedynym działającym
źródłem jest OpenCode (`deepseek-v4.1-flash`, retencja 0 dni, płatny).

Bezpośredni test na tych samych sześciu zadaniach (`docs/models/results/nvidia-ultra-vs-deepseek-2026-12-07.jsonl`):

| Zadanie | Nemotron Ultra (NVIDIA, free trial) | DeepSeek V4.1 Flash (OpenCode, płatny) | Wygrywa |
| --- | --- | --- | --- |
| OSK | policzył udział kosztów 41%, zauważył 1,5 h na lekcję i ryzyko nadgodzin | poprawne 3 punkty bez błędu, ale płytko: „koszty mogą być istotne”, zero wyliczeń | **Ultra** |
| SignalSend | wymyślił „case’y referencyjne” i załącznik, którego nie ma | kompletna odpowiedź, jedno pytanie, zero wymyślonych materiałów | **DeepSeek** (fakty) |
| SerwisPro | „pompa odpompująca”, dopisał sprawdzenie szczelności | tylko to, co było w zgłoszeniu | **DeepSeek** (bezpieczniejszy) |
| ePapug | nie odpowiedział na „kiedy”, dodał ozdobnik prawny | nie odpowiedział na „kiedy” | remis — problem promptu |
| eSkarbonka | poprawny cytat i disclaimer | poprawny cytat i disclaimer | remis |
| Fleet Tech | dopowiedział przyczynę (utrata komunikacji, uszkodzenie układu) | odmówił zgadywania bez dokumentacji | **DeepSeek** |

Budżet był wyrównany: pierwszy przebieg DeepSeeka miał 500 tokenów i urwał się w dwóch zadaniach, więc OSK
i SignalSend powtórzono z `max_tokens=2500` (reasoning 380–615 tokenów). Dopiero ta powtórka jest podstawą tabeli;
surowe oba przebiegi są w `docs/models/results/`.

Czas: Ultra 2,39–4,73 s; DeepSeek 6,64–10,7 s przy 2500 tokenach. Ultra jest darmowy w trialu, DeepSeek
kosztuje ~$0,00026–0,00037 za zapytanie. Wniosek: **DeepSeek nie jest lepszy globalnie** — wygrywa na
dyscyplinie faktów (SignalSend, SerwisPro, Fleet), przegrywa na głębi analizy liczb (OSK) i jest 2–3×
wolniejszy. Nie ma podstaw, żeby zastąpić Ultra wszędzie.

### Jak to włączono

Profil może łączyć dostawców: domyślny `provider` plus nadpisania `providers` per model.

```json
"models": ["nvidia/nemotron-3.5-bolt-e4b", "deepseek-v4.1-flash"],
"providers": {"deepseek-v4.1-flash": "opencode"}
```

Router (`server/app/providers.py`) wysyła każdy model do jego dostawcy, a konflikt (ten sam model u dwóch
dostawców) blokuje start serwera. W `deploy/acer/app-profiles.example.json` Ultra w SignalSend zastąpiono
DeepSeekiem — jako model zapasowy, bo Bolt zostaje darmowy i pierwszy.

Wymaga: `OPENCODE_API_KEY` w `/etc/versus.env` i salda pay-as-you-go. Bez klucza profil z DeepSeek zwróci
czytelne 503, a reszta Versus działa dalej na NVIDIA.

## 10. Odtworzenie pomiaru

```bash
# klucz tylko ze środowiska, nigdy w komendzie
export OPENCODE_API_KEY="$(cat ~/.config/versus/opencode.key)"
python eval/opencode_compare.py --models deepseek-v4.1-flash,glm-5.3-flash \
  --apps osk,signalsend,serwispro,epapug,eskarbonka,fleet \
  --out docs/models/results/opencode-$(date +%F).jsonl
```

Skrypt pomiarowy nie jest częścią repo, bo zawiera ścieżki lokalne; wyniki i wnioski są w tym pliku.
