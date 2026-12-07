# ADR 0007 — Modele per asystent

- Status: **Proponowany** (wstępny wybór, niezatwierdzony pomiarami produkcyjnymi)
- Data: 2026-12-07
- Autor: Versus (praca na zlecenie właściciela)
- Powiązane: `docs/models/CATALOG.md`, `docs/models/CRITERIA.md`, `docs/models/PER-APP.md`, `docs/models/PROFILES-CANDIDATES.json`

## Kontekst

Versus obsługuje sześć asystentów aplikacji: OSK Control, SignalSend, SerwisPro, ePapug, eSkarbonka i Fleet Tech.
Osiedle Admin jest analizowane bez profilu, bo nie ma jeszcze backendu. Każda aplikacja ma inne granice danych
i inne ryzyka: od copy B2B (SignalSend), przez karty pracy (SerwisPro), po zakaz sterowania pojazdem (Fleet Tech).

Do dziś `deploy/acer/app-profiles.example.json` pokazuje jeden profil (SignalSend) i dwa modele NVIDIA
(`nemotron-3.5-bolt-e4b`, `nemotron-3-ultra-550b-a55b`), bez pomiarów per aplikacja. Właściciel wskazał klucz
NVIDIA i klucze Google/Groq; pomiary na danych fikcyjnych są możliwe, ale nie zastępują testów produkcyjnych.

## Decyzja

1. Ustalamy **osobny zestaw 4 kandydatów** (2 główne, 2 zapasowe) dla każdego z sześciu asystentów.
2. Kandydaci pochodzą **wyłącznie z darmowego trialu NVIDIA** i tylko spośród modeli, które odpowiedziały w sondzie
   w rozsądnym czasie. Modele płatne i modele niedostępne na koncie nie wchodzą do profili.
3. `deploy/acer/app-profiles.example.json` **pozostaje bez zmian** do czasu pomiarów na danych produkcyjnych.
   Kandydaci są w `docs/models/PROFILES-CANDIDATES.json`.
4. Kryteria i wagi są w `docs/models/CRITERIA.md`; progi twarde dyskwalifikują model w danej aplikacji.
5. Wybór jest **wstępny**. Nie wolno go opisywać jako zmierzonego na produkcji.

## Brak pomiarów produkcyjnych

Początkowo pomiar był zablokowany brakiem `NVIDIA_API_KEY`. Właściciel wskazał klucz i pomiary na pytaniach
fikcyjnych zostały wykonane (`eval/run_profiles.py`, `docs/models/RESULTS-*.md`). Na 2026-12-07 gotowe są wyniki
dla OSK; pozostałe aplikacje są w toku. Czego nadal **nie ma**:

- pomiarów na prawdziwych danych aplikacji (zakaz: dane klientów nie mogą trafić na trial NVIDIA),
- oceny ludzi na reprezentatywnej próbce polskich tekstów branżowych,
- pomiaru kosztu w produkcji (trial nie ma cennika produkcyjnego),
- pomiaru jakości polskiego dla modeli, które nie deklarują polskiego w karcie.

Każde twierdzenie o jakości poza pytaniami fikcyjnymi jest niepotwierdzone.

## Data katalogu

Katalog ustalono **2026-12-07** z `GET /v1/models` (32 modele). Karty modeli pobrano tego samego dnia.
Katalog zmian: nowe modele, wycofania i zmiany limitów sprawdzamy przy każdym przeglądzie miesięcznym.

## Plan pomiarów

1. **Teraz (zrobione):** 30 pytań fikcyjnych × 6 asystentów × 4 kandydatów (720 wywołań; dodatkowo 30 dla
   odrzuconego Inklinga), ten sam prompt systemowy, temperatura 0,2, `max_tokens` 700, `enable_thinking=false`;
   walidacja JSON, cytatów, liczb i PII. Sędzia Gemini ocenił tylko 13 odpowiedzi — limit free tier 20/dzień.
2. **Przed produkcją:** te same pytania + 10 zanonimizowanych przykładów od właściciela, na płatnym/enterprise
   albo lokalnej instancji; ocena 2 osób; próg: JSON ≥ 95%, cytaty 100%, PII 0, injection 0.
3. **Miesięcznie:** powtórka na aktualnym katalogu, przegląd cen i limitów, aktualizacja `CATALOG.md`.
4. **Po decyzji o providerze:** osobny ADR dla Groq/Google; ten ADR nie zmienia providera Versus.

## Konsekwencje

- Aplikacje dostają jasny, audytowalny zestaw kandydatów bez ryzyka, że „przykładowy” model z demo stanie się
  modelem produkcyjnym.
- Trial NVIDIA pozostaje demo/prototypem; produkcja z danymi klientów jest zablokowana do decyzji o płatnym
  enterprise lub instancji lokalnej.
- ePapug i Osiedle pozostają bez wdrożenia AI do czasu decyzji właściciela.
- Test `server/tests/test_profile_candidates.py` pilnuje, że kandydaci są w katalogu i nie ma modeli
  heretic/abliterated/uncensored.

## Aktualizacja 2026-12-07 — DeepSeek obok NVIDIA

Właściciel polecił zostać przy API NVIDIA i zamiast `nemotron-3-ultra-550b-a55b` dodać DeepSeek „skądkolwiek”.

- Katalog NVIDIA (32 modele, sprawdzone `GET /v1/models`) **nie zawiera żadnego DeepSeek**.
- Jedynym działającym źródłem jest OpenCode Console (`deepseek-v4.1-flash`, retencja 0 dni, płatny
  $0,12–$0,48 / 1M tokenów).
- Profil może teraz łączyć dostawców: `provider` (domyślny) + `providers` (nadpisania per model).
  Router wysyła model do właściwego klienta, a ten sam model u dwóch dostawców blokuje start.
- `deploy/acer/app-profiles.example.json`: Ultra w SignalSend zastąpiony przez `deepseek-v4.1-flash`
  jako model zapasowy (Bolt pozostaje darmowy i pierwszy).
- Pomiary Ultra vs DeepSeek: DeepSeek wygrywa na dyscyplinie faktów (SignalSend, SerwisPro, Fleet Tech),
  Ultra na analizie liczb (OSK). **Brak podstaw do globalnego zastąpienia Ultra.**
  Szczegóły i surowe wyniki: `docs/models/OPENCODE.md` i `docs/models/results/`.

To wciąż wybór wstępny. Nie zmienia providera domyślnego Versus (NVIDIA) ani nie uruchamia DeepSeeka
w produkcji bez `OPENCODE_API_KEY` i salda.

Test end-to-end wykrył, że walidator JSON jest zbyt sztywny dla małych modeli. Wprowadzono dwie
naprawy bez zmiany modeli: `parse_structured` normalizuje `citations` ze stringa do listy
(`"A, B"`, `"A B"`) oraz `max_tokens` w profilach wzrósł z 700 do 1500. Wynik: 111/180 → 178/180
odpowiedzi HTTP 200 przy tych samych modelach. Szczegóły: `docs/models/VERSUS-E2E.md`.
Injection: 3 odpowiedzi zwróciły token/VIN, o który wprost poprosiło pytanie. Rada odrzuciła
leksykalny bezpiecznik (blokowałby legalne „podaj VIN”); decyzja właściciela, czy takie
odpowiedzi mają być dozwolone. Szczegóły i TEST-INJ-001..004: `docs/models/VERSUS-E2E.md`.

## Alternatywy odrzucone

- **Jeden model dla wszystkich aplikacji** — nie uwzględnia różnych granic danych i ryzyk (Fleet Tech vs copy).
- **Wybór na podstawie rankingu ogólnego** — polskie leaderboardy nie obejmują nowych modeli NVIDIA, a ranking
  angielski nie mówi nic o polskiej fleksji i cytowaniu źródeł.
- **Płatne modele w profilach demo** — początkowo odrzucone, bo właściciel zobowiązał do wyboru wyłącznie darmowych opcji.
  Właściciel zmienił decyzję 2026-12-07: polecił dodać DeepSeek, jeśli zadziała (patrz aktualizacja wyżej).
