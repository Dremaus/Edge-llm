# Modele rozumujące w Versus — przegląd i rekomendacja

Data: **2026-12-10**
Zakres: webowy czat Versus, selektor modeli, `Auto`, streaming, limity, UI, CSP, samouczek.
Poza zakresem: Android, agent z narzędziami, wdrożenie produkcyjne.

**Wniosek w jednym akapicie:** najpierw wdrożyć **Groq Qwen3.8-27B** jako realną, stosunkowo tanią ścieżkę reasoning (jeśli `GROQ_API_KEY` jest już ustawiony), a **NVIDIA Nemotron Ultra/Super** dodać tylko za bramką build/env, po naprawie maskowania i limitów, jako tryb demo/prototypowy. NVIDIA NIM trial jest darmowy, ale regulamin zabrania produkcji i pozwala używać treści do ulepszania produktów. DeepSeek, OpenRouter i QwenCloud wymagają nowego klucza/konta i płatności; GitHub Models zostało wyłączone 2026-07-30; lokalny model na 4 GB free RAM nie ma sensu jako funkcja reasoning. Draft #6 należy zamknąć.

---

## Status P0 (2026-12-10)

P0 z analizy jest zrealizowane na gałęzi `fix/reasoning-p0`, **bez UI rozumowania i bez nowych modeli**:

- **Jawne „off” i rejestr capability.** `server/app/thinking.py` ma `REASONING_CAPABILITIES` dla Ultra, Super, Bolt i Laguna. `off` jest wysyłane jawnie również wtedy, gdy model nie jest na liście `EDGE_THINKING_MODELS`: Ultra/Super dostają `reasoning_effort=none`, Bolt/Laguna `chat_template_kwargs.enable_thinking=false`. Ultra mapuje `short→medium`, `full→high`.
- **Maskowanie i domyślne odrzucanie reasoning.** `masked_stream()` usuwa `reasoning_content`, `reasoning` i `reasoning_details` z każdej delty, zanim trafi do klienta. Klient nie-streamingowy (`NvidiaClient.complete_usage` / `complete_message`, `OllamaClient.complete_message`) również nie zwraca tych pól. Test: delta z samym `reasoning_content` zawierająca sekret nie wychodzi do klienta.
- **Osobny budżet.** `Settings.reasoning_max_tokens` (`EDGE_REASONING_MAX_TOKENS`, domyślnie **1024**) ogranicza `reasoning_budget` dla Ultra. Globalny `MAX_TOKENS_CAP=4096` pozostaje bez zmian; budżet jest mniejszy od `max_tokens`.
- **Czytelny błąd.** Jeśli reasoning jest aktywny, a po zakończeniu `content` jest puste, stream dostaje zdarzenie `reasoning_empty` przed `[DONE]`, a ścieżka bez streamu zwraca HTTP 422 z komunikatem „Model wykorzystał cały budżet na rozumowanie. Zwiększ limit albo wyłącz myślenie.”
- **Testy na atrapie.** `server/tests/test_reasoning_p0.py` pokrywa każdy model z selektora (Ultra/Super/Bolt/Laguna), jawne off, mapowanie, budżet, filtrowanie streamu, brak streamu i pusty `content`. Zero prawdziwych wywołań API. Lokalnie: **484 passed, 6 skipped**.
- **Efekt uboczny dla agenta.** `NvidiaClient.complete_message` zwraca teraz poprawną wiadomość asystenta (a nie całą kopertę odpowiedzi) i usuwa z niej pola reasoning.
- **Czego P0 nie robi:** nie dodaje UI „Myśl dłużej”, nie włącza reasoning w `Auto`, nie zmienia `ci.yml`, CSP ani zależności. Rekomendacje R1/R2 i AC-005/AC-008/AC-010 pozostają do decyzji; P0 jest warunkiem wejścia.

## Status P1 Groq (draft)

- Flaga `EDGE_GROQ_REASONING=0` domyślnie; dopiero `=1` **i** `GROQ_API_KEY` w env dodaje model `EDGE_GROQ_REASONING_MODEL` (domyślnie `qwen/qwen3.8-27b`) do `/v1/models`, `meta.models` i `thinking_models`.
- `ProviderRouter` dostaje jawne mapowanie model → `groq`; bez flagi lub bez klucza model nie istnieje w API ani w UI.
- UI dostaje tylko nowy wpis w istniejącym selektorze modeli; nie ma nowego bloku „Tok rozumowania”. Istniejący select „Rozumowanie” (off/short/full) jest aktywny, bo `thinking_models` zawiera model Groq.
- `qwen/qwen3.8-27b` ma capability `effort` (`none`/`low`/`high`), `reasoning_format=parsed` i konserwatywny `max_tokens=2048`; reasoning jest nadal odrzucany przez P0.
- Testy `server/tests/test_groq_reasoning.py` używają atrapy; żadnych prawdziwych wywołań API. Ręczny smoke-test przez Versus (2026-12-10): `meta.models.groq` i `/v1/models` widoczne, odpowiedź 200, `content=391`, brak pól reasoning w body.



## 1. Jak Versus wybiera dostawcę i model (stan kodu)

### 1.1 Konfiguracja i dostawcy

- `server/app/config.py` — `Settings` czyta wyłącznie zmienne środowiskowe. Domyślny provider to `nvidia`, jeśli jest `NVIDIA_API_KEY`, inaczej `ollama`. Obsługiwani dostawcy: `nvidia`, `ollama`, `groq`, `google`, `opencode`.
- `Settings.allowed_models` to suma `router_model`, `main_model`, `alt_model`, `vision_model` i opcjonalnie `code_model`.
- Domyślne role w trybie NVIDIA:
  - `router` = `nvidia/nemotron-3.5-bolt-e4b`
  - `main` = `nvidia/nemotron-3-ultra-550b-a55b`
  - `alt` / `vision` = `nvidia/nemotron-3.5-super-vl-120b-a12b`
  - `code` = `poolside/laguna-xs-2.1`
- `server/app/providers.py` — `build_provider_clients()` tworzy `NvidiaClient` dla NVIDIA, Groq, Google i OpenCode (wszystkie OpenAI-compatible) oraz `OllamaClient`. Klient powstaje tylko wtedy, gdy klucz jest w env; NVIDIA powstaje zawsze, żeby brak klucza dawał czytelne 503.
- `ProviderRouter` wybiera klienta po modelu. Mapowanie model → provider pochodzi z profili aplikacji (`AppProfile.providers`). Konflikt (ten sam model u dwóch dostawców) blokuje start.
- Profile usługowe (`server/app/profiles.py`) mają własne `provider`, `models`, limity i `daily_tokens`; nie korzystają z ustawień „Rozumowanie” użytkownika.

### 1.2 Automatyczny dobór

`server/app/router.py` to mały graf LangGraph:

1. Reguły bez modelu: obraz → `vision`, kod → `code`.
2. Pozostałe zapytania klasyfikuje `router_model` jednym słowem: `simple`, `chat`, `code`, `multistep`.
3. `_pick_model`: `simple` → router, `vision` → vision, `code` → code (jeśli włączony), `chat`/`multistep` → `alt` przy `prefer_alt` (Bielik), inaczej `main`.
4. Błąd klasyfikatora → `chat` + `main`.

Router **nie ma pojęcia reasoning**: nie wybiera modelu rozumującego, nie przekazuje `reasoning` i nie rozróżnia „trudne” od „długie”. `Auto` jest więc dziś wyłącznie routingiem modeli, nie trybem myślenia.

### 1.3 UI i ustawienia

- `server/app/web/app.js` — `buildModelOptions()` dodaje do selektora: `auto`, main, vision, alt, router, code. Etykiety z `MODEL_LABELS`.
- `#setting-thinking` w `index.html` ma wartości `off` / `short` / `full`; jest globalne dla urządzenia i zapisywane w `Storage` (`DeviceSettings.thinking`).
- `buildModelOptions()` wyłącza select „Rozumowanie”, gdy `meta.thinking_models` jest puste. Dla NVIDIA domyślnie jest puste, więc **użytkownik nie może włączyć ani wyłączyć reasoning**.
- `server/app/web/app.js` parsuje SSE tylko z `choices[0].delta.content`. Nie ma obsługi `reasoning_content`, `reasoning` ani `reasoning_details`.

### 1.4 Streaming i limity

- `server/app/main.py` — `chat_completions()`:
  - `clean_params()` przyjmuje tylko `temperature`, `top_p`, `max_tokens`, `stop`; **`max_tokens` jest przycinane do 4096**.
  - `apply_thinking()` jest wywoływane tylko dla zwykłego czatu (nie profili usługowych).
  - streaming: `llm.stream()` → `guarded_stream()` → `masked_stream()` → `tee_stream_usage()`.
- `server/app/sse.py` — `DeltaCollector` zapisuje wyłącznie `delta.content`; `usage` z końcowego chunku. Reasoning nie jest zapisywany (dobrze) i nie jest liczony osobno (brak metryki).
- `server/app/main.py` — `masked_stream()` maskuje tylko delty z `content`. Delta z `reasoning_content` (bez `content`) przechodzi **bez maskowania**. To luka, jeśli reasoning ma trafić do UI.
- Limity: `MAX_MESSAGES=200`, `MAX_TEXT_CHARS=100_000`, `MAX_IMAGES=4`, `MAX_TOKENS_CAP=4096`, `request_timeout_s=300`, rate `30/min` + burst `10`, profile `max_tokens<=4096`. NIM ma 2 retry tylko przed pierwszym bajtem.

### 1.5 Obecny mechanizm „thinking”

`server/app/thinking.py`:

```python
LEVELS = ("off", "short", "full")
SHORT_MAX_TOKENS = 1500
EFFORT = {"off": "none", "short": "low", "full": "high"}

def apply_thinking(level, model, prefixes, params):
    if level not in LEVELS or not supports_thinking(model, prefixes):
        return dict(params)
    out = dict(params)
    out["reasoning_effort"] = EFFORT[level]
    if level == "short":
        out["max_tokens"] = min(int(out.get("max_tokens", 1500)), 1500)
    return out
```

To jest dobry zaczątek, ale nie pokrywa obecnych modeli NVIDIA:

- Ultra przyjmuje `none` / `medium` / `high`; `low` z `short` jest **nieprawidłowe** dla Ultra.
- Super przyjmuje `none` / `low` / `high`; `short` → `low` pasuje.
- Bolt i Laguna przyjmują `chat_template_kwargs.enable_thinking` (boolean), a nie `reasoning_effort`.
- Dla NVIDIA `EDGE_THINKING_MODELS` jest domyślnie puste, więc `thinking=off` **nie wysyła niczego**. Dokumentacja NIM mówi, że reasoning jest domyślnie włączony dla Ultra/Super/Bolt; to znaczy, że obecny „off” może nie wyłączać reasoning u dostawcy. To wymaga potwierdzenia testem na atrapie, nie produkcyjnym wywołaniem.

**Wniosek z kodu:** przed dodaniem UI trzeba naprawić trzy rzeczy: (1) jawny „off” per model, (2) mapowanie effort/budget per model, (3) maskowanie i zbieranie `reasoning_content`. Inaczej „Myśl dłużej” będzie albo kosztowną niespodzianką, albo wyciekiem.

---

## 2. Metoda i źródła

- Kod czytany wyłącznie z `server/app/**`, `server/tests/**`, `docs/**`; **nie czytano** `secrets/`, `tokens.json`, `pairing.json` ani plików env.
- Źródła publiczne sprawdzone **2026-12-10**; linki i daty w sekcji 12.
- Pomiary Versus, o których mowa, pochodzą z repo (`docs/models/*`, data 2026-12-07/08) i są oznaczone jako wewnętrzne, nie jako benchmark publiczny.
- Nie wykonywano żadnych płatnych wywołań API, nie zakładano kont, nie tworzono kluczy.

---

## 3. Opcje u dostawców już używanych przez Versus

### 3.1 NVIDIA NIM — Ultra 550B

**Fakty API** [S1]:

- `reasoning_effort`: `none` | `medium` | `high`; domyślnie `high`.
- `reasoning_budget`: od `-1` do `32768`; domyślnie `16384`; `-1` wyłącza egzekwowanie budżetu.
- Streaming zwraca `delta.reasoning_content` przed `delta.content`.
- `max_tokens` 1..32768; reasoning i odpowiedź dzielą ten sam budżet.
- `chat_template_kwargs.enable_thinking` również istnieje, ale API reference preferuje top-level `reasoning_effort`.

**Jakość:** klasa A+ (550B total / 55B active, rodzina frontier); brak pomiaru Versus z reasoningiem. **Opóźnienie:** wysokie ryzyko — wewnętrzna sonda Versus na krótkim promptcie z `max_tokens=700` zakończyła się timeoutem >240 s [S27]. To nie jest benchmark reasoning, ale wystarczający sygnał, żeby nie włączać Ultra „domyślnie dla wszystkich”. **Koszt:** trial NVIDIA $0 w limitach; produkcja wymaga AI Enterprise (od $4 500/GPU/rok) [S6][S7]. **Limit:** zależy od modelu/konta; trial nieprodukcyjny. **Klucz:** już skonfigurowany (bez nowego). **Prywatność:** trial pozwala NVIDIA używać User Content/Generated Content do ulepszania produktów (sekcja 3.3) i zabrania produkcji (1.2) [S6]. **API Versus:** najłatwiejsze z NVIDIA — wystarczy top-level `reasoning_effort` + `reasoning_budget`; obecny `NvidiaClient` już przekazuje dowolne `params`. **CSP/UI:** bez zmian CSP; UI potrzebuje bloku reasoning.

### 3.2 NVIDIA NIM — Super VL 120B

**Fakty API** [S2][S3]:

- `reasoning_effort`: `none` | `low` | `high`; domyślnie `high`.
- Reasoning jest domyślnie włączony; `enable_thinking:false` wyłącza.
- API reference zwraca `reasoning_content`; przewodnik NIM miejscami nazywa pole `reasoning`. Parser musi akceptować oba.
- Nie używać `thinking_token_budget` do Super — przy wyczerpaniu budżetu `content` bywa puste; sterować `reasoning_effort`/`enable_thinking`.

**Jakość:** klasa A (120B total / 12B active, vision); dobry kompromis jakości i kosztu. **Opóźnienie:** w pomiarach Versus bez reasoningu p50 ~1,1–1,3 s, p95 do ~5,1 s [S27]; reasoning podniesie to o tokeny myślenia, brak pomiaru. **Koszt:** trial $0; produkcja AI Enterprise. **Klucz:** istniejący. **Prywatność:** jak Ultra — trial. **API Versus:** obecny `short→low` pasuje; `full→high` pasuje; `off→none` pasuje. To najmniejsza zmiana po stronie mapowania. **CSP/UI:** bez zmian CSP.

### 3.3 NVIDIA NIM — Bolt E4B

**Fakty API** [S4]:

- Sterowanie: `chat_template_kwargs.enable_thinking: true|false`; brak `reasoning_effort`.
- Domyślnie `enable_thinking=true`.
- Streaming zwraca osobny `reasoning_content`; przy tool call na NVIDIA Cloud reasoning może wrócić w `content` (znane ograniczenie) — Versus chat bez narzędzi tego nie dotyka.

**Jakość:** klasa B (4B active, mały model); szybki, ale nie jest „frontier reasoning”. **Opóźnienie:** p50 ~0,65–1,2 s bez reasoningu [S27]; reasoning dodaje tokeny, nadal prawdopodobnie najszybszy z NVIDIA. **Koszt:** trial $0. **Klucz:** istniejący. **Prywatność:** trial. **API Versus:** wymaga gałęzi `chat_template_kwargs`, bo `reasoning_effort` nie jest wspierany. **CSP/UI:** bez zmian CSP; prosty toggle on/off, bez gradacji.

### 3.4 NVIDIA NIM — Laguna XS 2.1

**Fakty API** [S5]:

- `chat_template_kwargs.enable_thinking: true|false`; reasoning domyślnie włączony na hostowanym inference.
- `reasoning_content` w odpowiedzi; przy tool call trzeba zachować reasoning w historii.
- Model code/agent: 33B total / 3B active, 256K kontekstu; FP8 ~96 GB [S25].

**Jakość:** A dla kodu/agenta, B/C dla ogólnej rozmowy. **Opóźnienie:** w pomiarach Versus p95 21,9 s (SignalSend), 11,0 s (ePapug); za wolny do formularzy [S27]. **Koszt:** trial $0. **Klucz:** istniejący. **Prywatność:** trial. **API Versus:** gałąź `enable_thinking`; nie nadaje się na pierwszy model „Myśl dłużej” dla czatu. **CSP/UI:** bez zmian CSP.

### 3.5 Tabela zbiorcza — NVIDIA

| Opcja | Jakość reasoning | Opóźnienie | Koszt / plan | Limity | Nowy klucz? | Prywatność | Zgodność z API Versus | CSP/UI |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ultra 550B | A+ (frontier; brak pomiaru Versus) | wysokie; sonda timeout >240 s | trial $0; produkcja AI Enterprise | trial per konto/model; max_tokens 32k | nie | trial: treść może ulepszać NVIDIA; brak produkcji | top-level `reasoning_effort` + `reasoning_budget`; `reasoning_content` | CSP bez zmian; blok reasoning |
| Super VL 120B | A (120B/12B; vision) | p50 ~1,1–1,3 s bez reasoningu; reasoning + | trial $0; produkcja AI Enterprise | max_tokens 131k; reasoning dzieli budżet | nie | jak Ultra | `reasoning_effort` none/low/high; `reasoning_content`/`reasoning` | CSP bez zmian; blok reasoning |
| Bolt E4B | B (4B active) | p50 ~0,65–1,2 s bez reasoningu | trial $0 | `enable_thinking` bool; bez effort | nie | jak Ultra | `chat_template_kwargs.enable_thinking`; `reasoning_content` | CSP bez zmian; toggle on/off |
| Laguna XS 2.1 | A kod / B–C czat | p95 11–22 s w pomiarach | trial $0 | `enable_thinking` bool; 256K kontekstu | nie | jak Ultra | `enable_thinking`; `reasoning_content` | CSP bez zmian; tylko kod |

**Uwaga:** „trial $0” nie znaczy „można produkcyjnie”. Trial terms [S6] wprost zabraniają produkcji i pozwalają NVIDIA używać treści do ulepszania. To nie jest opcja dla danych klientów bez AI Enterprise/umowy.

---

## 4. Inni dostawcy

### 4.1 Groq — Qwen3.8-27B / GPT-OSS

**Fakty API** [S13][S14]:

- `qwen/qwen3.8-27b`: `reasoning_effort` = `none`, `default`, `low`, `medium`, `high`; `reasoning_format=parsed` zwraca osobne `reasoning`; `include_reasoning` steruje dołączaniem.
- `openai/gpt-oss-120b` / `20b`: `reasoning_effort` = `low`/`medium`/`high`; reasoning w `reasoning`; `reasoning_format` nie jest wspierany dla GPT-OSS.
- `reasoning_format=raw` wrzuca reasoning do `content` w tagach — nie używać; przy tools/JSON jest odrzucany.
- Free plan dla `qwen3.8-27b`: **30 RPM, 1 000 RPD, 8 000 TPM, 200 000 TPD** [S13]. Przy ~2–3k tokenów na odpowiedź dzienny limit tokenów daje realnie ~70–100 zapytań, nie 1 000.
- Retencja: domyślnie brak retencji danych inferencji; do 30 dni przy niezawodności/abusie; ZDR do włączenia; dane w US [S15].
- Adapter Groq **już istnieje** (`NvidiaClient` z `GROQ_BASE_URL`), jeśli `GROQ_API_KEY` jest w env.

**Jakość:** Qwen3.8-27B to duży model 27B, deklaruje reasoning i 100+ języków; brak pomiaru Versus. GPT-OSS-120B to 120B MoE, dobry reasoning, ale Groq zwraca reasoning w `reasoning` i ma inne ograniczenia. **Opóźnienie:** brak pomiaru Versus; Groq deklaruje szybki inference, ale reasoning generuje tokeny — nie obiecywać konkretnego p95 bez testu. **Koszt:** free plan w limitach; Developer plan wyższe limity (płatny). **Klucz:** jeśli już ustawiony, bez nowego; w przeciwnym razie nowy klucz/konto. **Prywatność:** najlepsza z analizowanych chmur po NVIDIA trial? Domyślnie brak retencji, 30 dni reliability, ZDR; US. **API Versus:** istniejący adapter; trzeba dodać `reasoning_format=parsed` i parser `reasoning` (nie `reasoning_content`). **CSP/UI:** bez zmian CSP; blok reasoning.

To jest najlepszy „pierwszy krok”, bo nie dodaje nowego dostawcy ani zależności, a daje realny, osobny strumień reasoning.

### 4.2 DeepSeek — Flash / V4-Pro

**Fakty API** [S8][S9]:

- `deepseek-flash` (V4.1 Flash) i `deepseek-v4-pro`; thinking domyślnie włączony.
- Sterowanie: `thinking: {type: enabled|disabled}` + `reasoning_effort: low|high|max` (medium→high, minimal→low).
- `reasoning_content` w wiadomości; `usage.completion_tokens_details.reasoning_tokens`.
- Thinking nie wspiera `temperature`/`presence_penalty`/`frequency_penalty` (są ignorowane).
- Ceny [S8]: Flash off-peak $0.15 input cache miss / $0.60 output za 1M; peak $0.30/$1.20. V4-Pro $0.66/$1.98 off-peak; $1.32/$3.96 peak. Thinking liczy się jako output.
- Kontekst 1M, output do 384K; concurrency 2500 (Flash) / 500 (Pro).

**Jakość:** A/A- (V4-Pro / V4.1 Flash; frontier, dobre rozumowanie); brak pomiaru Versus z reasoningiem. **Opóźnienie:** wewnętrzny pomiar OpenCode dla `deepseek-v4.1-flash` dał p50 ~5,96 s, max 18,13 s, reasoning 74–1340 tokenów; przy 700 `max_tokens` część odpowiedzi była pusta [S26]. **Koszt:** płatny balance; przykładowo 1k input + 1k output Flash off-peak ≈ $0,00075/zapytanie; 500 dziennie ≈ $0,38/dzień (~$11/mies.), a V4-Pro ~3,3× więcej. To szacunek, nie oferta. **Klucz:** nowy (`DEEPSEEK_API_KEY`) i konto. **Prywatność:** dane w Chinach; polityka open platform dopuszcza użycie odidentyfikowanych danych klienta do treningu, jeśli umowa nie stanowi inaczej [S10]. Wysokie ryzyko RODO; wymaga umowy/DPA i oceny. **API Versus:** `NvidiaClient` może obsłużyć base_url/klucz, ale trzeba dodać `thinking` + mapowanie effort; `reasoning_content`. **CSP/UI:** bez zmian CSP.

### 4.3 QwenCloud / Alibaba Model Studio

**Fakty API** [S11][S12]:

- `enable_thinking: true|false`; `thinking_budget` (1..32768, model-dependent); `reasoning_effort` (low/medium/xhigh; model-dependent).
- `reasoning_content` w streamie; thinking tokens billed as output.
- Qwen3.8-27B: thinking enabled by default; thinking can be >60% of output tokens; disabling reduces total latency 60–75% [S12].
- `thinking_budget` i `reasoning_effort` nie mogą być używane razem w modelach, które tego zabraniają.
- Qwen3 open-source modele wymagają streamingu; `max_tokens` w thinking ma zakres 1..32768; rekomendowane `max_completion_tokens`.

**Jakość:** A-/B+ (Qwen3.8-27B); deklaruje 100+ języków, brak pomiaru Versus. **Opóźnienie:** tokeny thinking mogą dominować; bez pomiaru. **Koszt:** płatny; brak wiarygodnej ceny w tym przeglądzie. **Klucz:** nowy/konto Alibaba Cloud; region-specific. **Prywatność:** zależy od regionu i umowy; wymaga DPA; dane mogą być poza UE. **API Versus:** nowy adapter/parametry; `NvidiaClient` może przekazać `enable_thinking`/`thinking_budget`, ale trzeba rozszerzyć walidację. **CSP/UI:** bez zmian CSP.

### 4.4 OpenRouter

**Fakty API** [S16][S17][S18]:

- `reasoning` object: `effort` (max/xhigh/high/medium/low/minimal/none), `max_tokens`, `enabled`, `exclude`.
- Chat Completions zwraca `reasoning` / `reasoning_details`; reasoning tokens count as output and against `max_tokens`.
- Free: 50 req/day, 20/min; 25+ free models; po zakupie $10 → 1 000/day. Paid: pass-through provider price + 5,5% fee przy zakupie kredytów.
- OpenRouter nie trenuje na danych; prompty nie są przechowywane, chyba że użytkownik włączy logowanie; polityka providera zależy od modelu; ZDR routing dostępny, ale wymaga konfiguracji [S18].

**Jakość:** zależy od modelu; można wybrać DeepSeek/Qwen/Gemini/GPT-OSS. **Opóźnienie:** zależy od providera; brak pomiaru Versus. **Koszt:** free limit 50/day; paid pass-through. **Klucz:** nowy. **Prywatność:** OpenRouter sam nie trenuje, ale provider może; trzeba pinować model/provider i ZDR. **API Versus:** nowy adapter dla `reasoning` object i `reasoning_details`; nie pasuje 1:1 do obecnego `NvidiaClient`. **CSP/UI:** bez zmian CSP.

### 4.5 Google Gemini

**Fakty API** [S19]:

- OpenAI-compatible endpoint `https://generativelanguage.googleapis.com/v1beta/openai/`.
- `reasoning_effort` mapuje się na `thinking_level` (Gemini 3/4) lub `thinking_budget` (2.5); `none` wyłącza tylko 2.5; Gemini 3/4 nie można całkowicie wyłączyć.
- OpenAI compatibility ma ograniczenia; myśli mogą nie być zwracane bez `extra_body.google.thinking_config.include_thoughts`; `reasoning_content` może być dostępne tylko wtedy.
- Free tier: w EEA/UK API Clients tylko Paid Services (repozytoryjna analiza [S28]); free może być używany do ulepszania.

**Jakość:** A dla Gemini 4/3.8; brak pomiaru Versus. **Opóźnienie:** zależne od modelu; thinking może być znaczący. **Koszt:** free tier ograniczony regionalnie; paid. **Klucz:** może już być (`GOOGLE_API_KEY`/`GEMINI_API_KEY`), ale nowy model może wymagać dostępu. **Prywatność:** free tier nie dla EEA produkcji; paid wymaga umowy. **API Versus:** adapter istnieje; `reasoning_effort` mapuje się, ale zwracanie reasoning jest niepewne. **CSP/UI:** bez zmian CSP.

### 4.6 GitHub Models

GitHub Models **zostało w pełni wyłączone 2026-07-30**: playground, katalog, inference API i BYOK nie są dostępne [S20]. Nie jest opcją. Nie planować migracji; GitHub odsyła do Azure AI Foundry/Copilot.

### 4.7 OpenCode / draft #6

- OpenCode Console/Zen jest już obsługiwany przez `ProviderRouter` (`opencode`), ale to gateway płatny (saldo pay-as-you-go); model Go nie powinien być backendem produktu [S26]. `deepseek-v4.1-flash` ma w analizie 0-dniową retencję i jest sensowny jako płatny kandydat, ale wymaga salda i klucza.
- Draft #6 dodaje `xtools-at/DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic` jako lokalny model `candidate`, min. 16 GB RAM. To 9B „heretic”, czyli łamie zasadę repo „żadnych modeli heretic/abliterated/uncensored” [S27], nie pasuje do 4 GB free RAM, a `device/models.yaml` i tak nie parsuje się jako YAML. **Rekomendacja: zamknąć #6, nie przenosić do rozważań.**

---

## 5. Model lokalny na serwerze domowym (4 rdzenie, 7,8 GB RAM, bez GPU, ~4 GB free)

To nie jest opcja „reasoning” w rozumieniu produktu. Policzmy uczciwie:

- Qwen3-4B Q4_K_M: **2,5 GB** wag; przy 4k kontekstu ~3,8 GB, przy 8k ~4,2–4,3 GB z KV cache i runtime [S21][S23][S24]. 4 GB free to styk bez miejsca na OS, Versus, SQLite i bufor.
- Qwen3-1.7B Q8_0: **1,83 GB** wag [S22]; wejdzie, ale to model 1,7B — reasoning będzie znacznie słabszy niż 27B/120B/550B.
- CPU-only, 4 rdzenie: brak GPU oznacza, że każdy token czyta wagi z pamięci; realnie licz na kilka tokenów/s, nie dziesiątki. Przy 1 000–2 000 tokenów myślenia to **minuty** na jedno pytanie. To nie jest interaktywny czat.
- Jakość: mały model 4B w trybie thinking bywa pomocny do prostych zadań, ale nie zastąpi 27B+; polszczyzna i dziedziny (prawo, kod, analiza) będą słabsze. Nie ma baseline Versus dla 4B reasoning.

**Werdykt:** lokalny reasoning na tym sprzęcie **nie ma sensu jako funkcja użytkowa**. Można co najwyżej trzymać Qwen3-1.7B/4B jako offline fallback do prostych odpowiedzi bez reasoning, ale nie jako „Myśl dłużej”. Draft #6 (9B, 16 GB) jest jeszcze mniej realny.

---

## 6. Macierz porównawcza

Legenda: jakość to klasa jakościowa na podstawie rozmiaru/rodziny i dokumentacji, **nie benchmark Versus z reasoningiem**; „brak pomiaru” oznacza brak danych, nie złą jakość.

| Opcja | Jakość | Opóźnienie | Koszt / plan | Limity | Nowy klucz? | Prywatność | API Versus: reasoning | CSP/UI |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Groq Qwen3.8-27B** | A-/B+ | brak pomiaru; Groq szybki, ale reasoning + tokeny | free plan w limitach; Developer płatny | 30 RPM, 1k RPD, 8k TPM, 200k TPD | nie, jeśli `GROQ_API_KEY` jest | brak retencji domyślnie; 30 dni reliability; ZDR; US | `reasoning_format=parsed` → `reasoning`; `reasoning_effort` | CSP bez zmian; blok reasoning |
| **NVIDIA Ultra 550B** | A+ | wysokie; sonda timeout >240 s | trial $0; produkcja AI Enterprise | trial per konto; max 32k | nie | trial: treść do ulepszania; brak produkcji | `reasoning_effort` none/medium/high + `reasoning_budget`; `reasoning_content` | CSP bez zmian; blok reasoning |
| **NVIDIA Super VL 120B** | A | p50 ~1,1–1,3 s bez reasoningu; + reasoning | trial $0; produkcja AI Enterprise | max 131k; reasoning dzieli budżet | nie | trial: jak Ultra | `reasoning_effort` none/low/high; `reasoning_content`/`reasoning` | CSP bez zmian; blok reasoning |
| **NVIDIA Bolt E4B** | B | p50 ~0,65–1,2 s bez reasoningu | trial $0 | `enable_thinking` bool | nie | trial: jak Ultra | `chat_template_kwargs.enable_thinking`; `reasoning_content` | CSP bez zmian; toggle |
| **NVIDIA Laguna XS 2.1** | A kod / B–C czat | p95 11–22 s | trial $0 | `enable_thinking` bool | nie | trial: jak Ultra | `enable_thinking`; `reasoning_content` | CSP bez zmian; tylko kod |
| **DeepSeek V4.1 Flash** | A- | p50 ~5,96 s (OpenCode, reasoning) | płatny; ~$0,00075/zapytanie (szac.) | 1M kontekst; 384k output; 2500 concurrency | tak | Chiny; możliwy trening na odidentyfikowanych danych; wymaga DPA | `thinking` + `reasoning_effort`; `reasoning_content` | CSP bez zmian; blok reasoning |
| **DeepSeek V4-Pro** | A | wyższe niż Flash | ~3,3× Flash | 500 concurrency | tak | jak Flash | jak Flash | CSP bez zmian |
| **QwenCloud Qwen3.8-27B** | A- | thinking >60% output; bez pomiaru | płatny | region/konta; thinking budget | tak | zależna od regionu/umowy | `enable_thinking` + `thinking_budget`/`reasoning_effort`; `reasoning_content` | CSP bez zmian |
| **OpenRouter** | zależna od modelu | zależna od providera | free 50/day; paid pass-through + 5,5% | 20 RPM/50 RPD free; 1k/day po $10 | tak | OpenRouter nie trenuje; provider wg modelu; ZDR routing | `reasoning` object; `reasoning_details` | CSP bez zmian |
| **Gemini 4/3.8** | A | zależna od modelu | free tier EEA ograniczony; paid | 1M kontekst; 65k output | może istnieć | free nie dla EEA produkcji | `reasoning_effort` → thinking; reasoning może nie wracać | CSP bez zmian |
| **GitHub Models** | — | — | — | — | — | — | **wyłączone 2026-07-30** | — |
| **Lokalny Qwen3-4B** | C/C+ | minuty na CPU | $0 API, koszt sprzętu | 4 GB free to styk | nie | najlepsza | `enable_thinking`/`/think`; `reasoning_content` | CSP bez zmian; ale UX zły |
| **Draft #6 9B heretic** | — | — | — | wymaga 16 GB | — | — | nie | odrzucony |

---

## 7. Projekt UI

### 7.1 Przełącznik „Myśl dłużej” czy osobne modele?

**Rekomendacja: przełącznik per wiadomość**, a nie duplikowanie modeli w selektorze.

Powody:

- Model jest ten sam; różni się effort/budget. Osobne wpisy „Ultra (myśli)” i „Ultra (szybko)” zaśmiecają selektor i psują `Auto`.
- Przełącznik może być ukryty/disabled, gdy model nie wspiera reasoning; nie udaje funkcji.
- Łatwiej pokazać koszt/opóźnienie i zebrać metrykę.
- Osobne modele mogą wrócić później jako „presety” (Szybko / Dokładnie), ale nie jako osobne ID modeli.

### 7.2 Miejsce i stany

- W composerze, w wierszu `.composer-top`, obok modelu: przycisk-toggle `Myśl dłużej` z `aria-pressed`.
- Widoczny tylko gdy `meta.reasoning_models[selected]` istnieje i flaga build jest włączona.
- Gdy model nie wspiera: przycisk `hidden` lub disabled z `title`/`aria-describedby` „Ten model nie ma trybu rozumowania”. Nie zostawiać martwego toggle.
- Po włączeniu: krótka notka `Dłużej: reasoning zwiększa opóźnienie i zużycie tokenów` oraz — dla NVIDIA trial — `Dane mogą trafić do dostawcy (NVIDIA trial)`. To nie może być ukryte w tooltipie.
- Przy `Auto`: etykieta `Auto — myśl, gdy warto` i wybór modelu dopiero po routingu; użytkownik widzi wynikowy model w chipie.

### 7.3 Blok „Tok rozumowania”

- Domyślnie **zwinięty**.
- Struktura:
  - `<button type="button" class="reasoning-toggle" aria-expanded="false" aria-controls="reasoning-<id>">Tok rozumowania <span class="reasoning-count">…</span></button>`
  - `<div id="reasoning-<id>" class="reasoning-body" hidden>` z `role="region"` i `aria-label="Tok rozumowania"`.
- W czasie streamu: przycisk pokazuje `Myśli…` i licznik tokenów (jeśli dostawca go daje); **nie** ogłaszać każdego tokenu przez `aria-live`. Osobny `role="status"` tylko na „Myśli…” / „Gotowe”.
- Po zakończeniu: `Tok rozumowania · 1 234 tok.`; `usage.completion_tokens_details.reasoning_tokens`, a jeśli brak — szacunek z długości (wyraźnie „~”).
- Renderować przez `textContent`/`pre-wrap`, nie `innerHTML`; jeśli markdown, tylko po sanacji. Reasoning może zawierać fragmenty promptu i PII — traktować jak treść wrażliwą.
- `max-height: 40dvh; overflow: auto; overflow-wrap: anywhere;` — długi reasoning nie rozpycha 320 px. To jest wewnętrzny scroll **bloku reasoning**, nie panelu samouczka; użytkownik może go przewinąć.
- Na 320 px toggle zawija się pod selektor (full width, min-height 44 px); blok tekstu nie powoduje poziomego scrolla.

### 7.4 Limit tokenów myślenia

- Dla Ultra: `reasoning_budget` 2 048 (krótko) / 8 192 (dłużej), maks. 32 768; `max_tokens` musi być **większy** niż budżet reasoning, inaczej `content` może być puste.
- Dla Super: tylko `reasoning_effort`; nie używać `thinking_token_budget` (znane puste `content`).
- Dla Bolt/Laguna: boolean; brak budżetu.
- Dla DeepSeek/Qwen/Groq: effort; budżet tylko tam, gdzie API go wspiera (Qwen `thinking_budget`, OpenRouter `reasoning.max_tokens`).
- UI: select `Budżet myślenia: 2k / 4k / 8k` tylko gdy model wspiera budżet; inaczej `Limit łączny: 8k` i informacja, że reasoning dzieli limit z odpowiedzią.
- Serwer: nowy limit `reasoning_max_tokens` (np. 8192) i `max_tokens` = `max(reasoning_budget + 1024, user_max)`, cap 16384; nie podnosić globalnego `MAX_TOKENS_CAP` bez flagi.

### 7.5 Wpływ na Automatyczny dobór

Rekomendacja:

- `reasoning=false`: obecny routing; dodatkowo **jawnie wyłączyć** reasoning u modeli, które domyślnie go włączają (`reasoning_effort=none` / `enable_thinking=false`). To naprawia ukryty koszt.
- `reasoning=true`:
  - `simple` → router model bez reasoning (nie płacić za „jaka stolica”).
  - `chat` → main/alt z `medium` (Ultra) lub `low` (Super), budget 2–4k.
  - `multistep` → main z `high` lub `medium` + budget 8k; tylko tu „Myśl dłużej” ma być domyślnie sugerowane.
  - `code` → code model z `enable_thinking=true` (Bolt/Laguna) tylko jeśli użytkownik włączył toggle; inaczej off.
  - `vision` → bez reasoning; jeśli użytkownik wybierze Super i włączy toggle, `low` (ale nie domyślnie w `Auto`).
- `Auto` nie powinien „zgadywać” reasoning na podstawie samej długości tekstu. Reguła: toggle użytkownika + route; ewentualnie `multistep` i tekst > 200 znaków.
- W odpowiedzi dodać `X-Versus-Reasoning: 1` i `X-Versus-Reasoning-Effort: medium`; UI pokazuje chip `reasoning: medium` obok modelu.

### 7.6 Samouczek

- Dodać **opcjonalny 5. krok** `try-reasoning` tylko gdy flaga i model wspierają reasoning:
  - tytuł: „Włącz myślenie”
  - `why`: „Model pokaże tok rozumowania. To dłużej i zużywa więcej tokenów.”
  - anchor: `reasoning-toggle`
  - doneWhen: „Włączono myślenie i przyszła odpowiedź.”
- Gdy flaga off lub model bez reasoning: krok znika, licznik zostaje 4/4. To wymaga rozszerzenia `tutorialAvailableSteps()` o capability, nie zmiany istniejących 4 kroków.
- Na 320 px krok musi mieć tytuł ≤ 40 znaków i `why` ≤ 120 znaków; panel pokazuje tylko bieżące zadanie, bez wewnętrznego scrolla (zgodnie z istniejącym samouczkiem).

### 7.7 CSP i bezpieczeństwo UI

- Wszystkie wywołania dostawców są server-side; `connect-src` w `UI_CSP` pozostaje `'self'`. Nie dodawać domen dostawców do CSP.
- Bez `'unsafe-inline'`; toggle i blok to pliki CSS/JS.
- Reasoning renderować jako tekst; nie wstawiać HTML z modelu.
- Nie logować reasoning; nie zapisywać w historii; nie wysyłać w kolejnych turach (chyba że tools, ale to poza zakresem).
- Maskować reasoning tym samym `guard_text` co content; poprawić `masked_stream`, żeby nie przepuszczał `reasoning_content` bez maskowania.

---

## 8. Kontrakt API i backend

### 8.1 Propozycja kontraktu

Żądanie (nowe, opcjonalne pole; tylko dla zalogowanego czatu, nie profili usługowych):

```json
{
  "model": "qwen/qwen3.8-27b",
  "reasoning": {
    "enabled": true,
    "effort": "medium",
    "budget": 4096
  },
  "messages": [{"role": "user", "content": "..."}],
  "stream": true
}
```

Walidacja:

- `enabled`: bool.
- `effort`: `none|minimal|low|medium|high|xhigh|max` — mapowane per model; nieznane odrzucone 400/422.
- `budget`: int 0..8192 (lub modelowy limit); `0` = bez budżetu; `null` = model default.
- `reasoning` tylko dla modeli z capability; inaczej 400 „Model nie wspiera rozumowania” (albo ignorowane z `Warning`? — rekomendacja: 400, żeby nie ukrywać).
- `max_tokens`: nadal cap 4096 w trybie bez reasoning; w trybie reasoning podnieść do 16384 tylko dla żądania z `reasoning.enabled` i modelu z budżetem.

Odpowiedź SSE:

```text
data: {"choices":[{"delta":{"reasoning_content":"..."}}]}
data: {"choices":[{"delta":{"content":"..."}}]}
data: {"choices":[],"usage":{"completion_tokens_details":{"reasoning_tokens":1234}}}
data: [DONE]
```

- Akceptować `reasoning_content` i `reasoning` (Groq/Super) oraz `reasoning_details` (OpenRouter) w parserze; normalizować do `reasoning_content` dla UI.
- `X-Versus-Model`, `X-Versus-Route`, `X-Versus-Reasoning`, `X-Versus-Reasoning-Effort` w nagłówkach.
- `finish_reason=length` + pusty `content` → 422/SSE error „Model zużył cały budżet na rozumowanie; zwiększ limit albo wyłącz myślenie”. Nie pokazywać 200 z pustą odpowiedzią.
- `usage.completion_tokens_details.reasoning_tokens` do licznika; jeśli brak, szacować z długości i oznaczyć `~`.

### 8.2 Rejestr capability per model

Zamiast globalnego `EFFORT`:

```python
REASONING = {
  "nvidia/nemotron-3-ultra-550b-a55b": {
    "kind": "effort_budget", "off": "none", "short": "medium", "full": "high",
    "budget": True, "max_budget": 32768,
  },
  "nvidia/nemotron-3.5-super-vl-120b-a12b": {
    "kind": "effort", "off": "none", "short": "low", "full": "high", "budget": False,
  },
  "nvidia/nemotron-3.5-bolt-e4b": {
    "kind": "toggle", "field": "chat_template_kwargs.enable_thinking",
  },
  "poolside/laguna-xs-2.1": {
    "kind": "toggle", "field": "chat_template_kwargs.enable_thinking",
  },
  "qwen/qwen3.8-27b": {
    "kind": "effort", "off": "none", "short": "low", "full": "high", "budget": False,
  },
  "deepseek-flash": {
    "kind": "toggle_effort", "off": "disabled", "short": "low", "full": "high",
    "budget": False,
  },
}
```

- `meta` zwraca `reasoning_models` z capabilities, nie tylko `thinking_models`.
- `thinking_models` zostaje jako zgodność wsteczna; nowy kod korzysta z rejestru.
- `off` musi być **jawnie wysyłane** dla modeli, które domyślnie myślą.

### 8.3 Routing i limity

- `ModelRouter.route(..., reasoning=False)`; `RouterState` dostaje `reasoning` i `reasoning_effort`.
- `_pick_model` bez zmian; `reasoning` tylko modyfikuje parametry wybranego modelu, nie wybiera „reasoning model” poza main/alt.
- Dla `simple` i `vision` nie włączać reasoning, nawet jeśli toggle on; UI ma pokazać „Auto: bez rozumowania dla tego pytania”.
- Dla profili usługowych: albo dodać `reasoning` do `AppProfile` (osobny PR), albo jawnie 400 „Profil nie wspiera reasoning”. Nie dodawać po cichu.
- Budżety: `reasoning_budget`/`thinking_budget` nie może być ≥ `max_tokens`; walidować i poprawiać lub odrzucać.
- Timeout: 300 s wystarczy na trial, ale UI musi pokazywać „Myśli…” i elapsed; nie ufać, że pierwszy token przyjdzie szybko.

### 8.4 Bezpieczeństwo i prywatność

- `masked_stream` musi maskować `reasoning_content`/`reasoning` tak samo jak `content`; inaczej reasoning może ujawnić PII, tokeny, sekrety.
- `DeltaCollector` może zbierać reasoning tylko do metryki i **nie** zapisywać go w historii; `save_reply` dostaje wyłącznie `content`.
- Nie logować reasoning ani pełnego promptu; logować model, effort, reasoning_tokens, czas, outcome.
- Nie wysyłać reasoning z powrotem do modelu w zwykłym czacie (DeepSeek/Qwen zalecają tylko przy tools; Versus chat bez tools).
- Dla NVIDIA trial: flaga `EDGE_REASONING_NVIDIA=1` + `EDGE_REASONING_TRIAL_ACK=1`; bez obu — brak UI i brak params. To bramka build/env, nie ustawienie użytkownika.
- Dla Groq: jeśli `GROQ_API_KEY` nie jest ustawiony, UI nie pokazuje modelu; nie tworzyć klucza.
- CSP bez zmian; `connect-src` nie rozszerzać.

---

## 9. Rekomendacja

### 9.1 Kolejność

**R1 — Groq Qwen3.8-27B (pierwszy, jeśli `GROQ_API_KEY` jest już ustawiony).**

- Istniejący adapter, zero nowych zależności, zero nowego dostawcy.
- `reasoning_format=parsed` daje osobne `reasoning`; `reasoning_effort` low/medium/high pasuje do `short/full`.
- Free plan: 30 RPM, 1k RPD, 8k TPM, 200k TPD — wystarczy do demo i małego ruchu; przy 2–3k tokenów na odpowiedź dzienny limit tokenów daje ~70–100 zapytań.
- Prywatność: brak retencji domyślnie, 30 dni reliability, ZDR; US. Lepsze niż NVIDIA trial.
- To pozwala naprawić i przetestować plumbing (maskowanie, parser, blok UI) na realnym strumieniu reasoning bez nowego vendor lock-inu.
- Warunek: jeśli klucza nie ma, to nie jest „bez nowego klucza”; wtedy R1 przechodzi na później, a pierwszym widocznym trybem może być tylko NVIDIA demo za flagą.

**R2 — NVIDIA Nemotron Ultra/Super za bramką build/env (drugi, tylko demo/prototyp).**

- Ultra: `reasoning_effort=medium` + `reasoning_budget=4096` dla „Myśl dłużej”; `high` tylko dla multistep.
- Super: `reasoning_effort=low/high`; lepszy stosunek opóźnienia do jakości i vision.
- Bolt: `enable_thinking` bool jako tani, szybki wariant.
- Nie włączać na produkcji: trial terms [S6] zabraniają produkcji i pozwalają używać treści; potrzebny AI Enterprise lub partner. Ultra ma dodatkowo ryzyko timeoutu >240 s.
- Flaga: `EDGE_REASONING_NVIDIA=0` domyślnie; `=1` + `EDGE_REASONING_TRIAL_ACK=1` dopiero po decyzji właściciela. To nie jest runtime toggle dla użytkownika.

**Czego nie wdrażać teraz:**

- DeepSeek direct — nowy klucz, płatny, Chiny, trening; dopiero po DPA i budżecie.
- OpenRouter — nowy klucz, free 50/day, privacy per provider; dopiero gdy potrzebny szeroki katalog.
- QwenCloud — nowy klucz/region; dopiero po wyborze modelu i ceny.
- Gemini — free tier EEA nieprodukcyjny; paid dopiero po umowie.
- GitHub Models — wyłączone.
- Lokalny 4B — nie na tym sprzęcie.
- Draft #6 — zamknąć.

### 9.2 Kryteria akceptacji

| ID | Kryterium | Test |
| --- | --- | --- |
| **AC-001** | Domyślnie flaga reasoning jest wyłączona; bez flagi żądania do dostawców nie zawierają nowych pól reasoning, a UI nie pokazuje toggle. | pytest: fake klient, snapshot params; E2E: brak `reasoning-toggle`. |
| **AC-002** | Dla modeli domyślnie rozumujących `off` wysyła jawne `none`/`false`; nie ma ukrytego reasoning. | Unit: capability registry; fake transport sprawdza `reasoning_effort=none` / `enable_thinking=false`. |
| **AC-003** | Ultra `short` mapuje się na `medium` (nie `low`), `full` na `high`; `reasoning_budget` ≤ 8192 i < `max_tokens`. | Unit: tabela mapowań; walidacja 400 dla `low` na Ultra. |
| **AC-004** | Super `short→low`, `full→high`, `off→none`; Bolt/Laguna `off→false`, `on→true`; brak `reasoning_effort` dla toggle. | Unit: fake provider zapisuje payload. |
| **AC-005** | Stream parser akceptuje `reasoning_content`, `reasoning` i `reasoning_details`; UI pokazuje blok domyślnie zwinięty; `aria-expanded` zmienia się; tekst nie jest HTML. | Vitest/Playwright z fake SSE; axe. |
| **AC-006** | Reasoning jest maskowany tak samo jak content; nie trafia do historii, logów ani kolejnych tur. | Unit: `masked_stream` z PII/tokenem; storage fake; log capture. |
| **AC-007** | `finish_reason=length` z pustym `content` daje czytelny błąd i propozycję „zwiększ budżet / wyłącz myślenie”; nie ma 200 z pustą odpowiedzią. | Fake stream: reasoning > max_tokens; API test. |
| **AC-008** | `Auto` z reasoning on: `simple` i `vision` bez reasoning; `chat` medium; `multistep` high; `code` tylko z toggle. | Router unit tests; header `X-Versus-Route`/`X-Versus-Reasoning`. |
| **AC-009** | 320 px: toggle i blok reasoning bez poziomego scrolla; toggle min. 44 px; blok `overflow-wrap:anywhere`; axe 0. | Playwright 320/375/1280, axe WCAG 2.2 AA. |
| **AC-010** | Samouczek: 4 kroki bez flagi; 5. krok `try-reasoning` tylko z flagą i capability; 320 px nadal jedna karta + expand. | Tutorial E2E; localStorage; axe. |
| **AC-011** | CSP bez zmian: `connect-src 'self'`, brak `unsafe-inline`; żadnych nowych domen w UI. | pytest CSP; E2E CSP violations = 0. |
| **AC-012** | Wszystkie testy używają atrapy dostawcy; zero prawdziwych wywołań API, zero sekretów w repo; `ci.yml` bez zmian. | CI; grep; `git diff`. |

### 9.3 Plan wdrożenia

1. **P0 — naprawa fundamentu (osobny PR, bez UI):** rejestr capability, jawne `off`, maskowanie reasoning, parser streamu, limity, testy fake.
2. **P1 — Groq reasoning za flagą:** `EDGE_REASONING=1`, model `qwen/qwen3.8-27b`, toggle, blok, 429 fallback, testy.
3. **P2 — NVIDIA demo gate:** Ultra/Super/Bolt, `EDGE_REASONING_NVIDIA=1` + trial ack, warning, latency gate, testy fake.
4. **P3 — dopiero po decyzji właściciela:** DeepSeek/OpenRouter/QwenCloud, DPA, budżet, ewentualnie AI Enterprise.

---

## 10. Council

**Architect (moja pozycja początkowa):** najpierw Super VL/Ultra, bo są już w selektorze i mają istniejący klucz; Super pasuje nawet do obecnego `short→low`. Potem dodawać innych.

**Skeptic:** „Nie wysyłaj NVIDIA teraz. Groq ma już adapter; napraw plumbing, zanim dodasz drugiego dostawcę. NVIDIA trial to zobowiązanie prawne, nie feature flag.” [S30]

**Pragmatist:** „Groq pierwszy — zero nowego klucza i zero nowego adaptera; NVIDIA Ultra za flagą, bo jest domyślnym modelem, ale trial nie może być produkcją.” [S30]

**Critic:** „Groq pierwszy; NVIDIA tylko za bramką provider/build, nigdy runtime toggle, po maskowaniu i rejestrze parametrów. `reasoning_budget` 32768 vs `max_tokens` 4096 to cichy truncation.” [S30]

**Verdict:**

- **Consensus:** Groq pierwszy; NVIDIA tylko za bramką build/env, po naprawie maskowania i limitów.
- **Strongest dissent:** moja początkowa teza „Super/Ultra first” została odrzucona 3:1; argument o trial terms i istniejącym adapterze Groq jest mocniejszy.
- **Premise check:** Skeptic zauważył, że problem nie jest „który model”, tylko „czy plumbing w ogóle działa”.
- **Rekomendacja:** R1 Groq Qwen3.8-27B (warunkowo, jeśli klucz istnieje), R2 NVIDIA Ultra/Super za flagą demo. DeepSeek/OpenRouter/QwenCloud później; GitHub i draft #6 odrzucone.

**Czego council nie rozstrzygnął:** czy `GROQ_API_KEY` jest już ustawiony (nie wolno czytać env). To warunek wejścia R1; bez niego pierwszy widoczny tryb może być tylko NVIDIA demo za flagą.

---

## 11. Wkład skilli

- **search-first:** najpierw przeszukano repo i znaleziono istniejący `thinking.py`, `NvidiaClient`, `ProviderRouter`, `thinking_models` i UI `setting-thinking`. Decyzja: **extend**, nie budować drugiego mechanizmu. Pozwoliło to też znaleźć ukryty „off” i limit 4096.
- **deep-research:** zbudowano plan 6 pytań (NVIDIA, DeepSeek, Qwen, Groq, OpenRouter/GitHub, lokalny sprzęt), sprawdzono oficjalne dokumenty i daty dostępu; każda istotna teza ma źródło.
- **cost-aware-llm-pipeline:** dodano budżety reasoning, rozdzielenie `max_tokens`/`reasoning_budget`, limity TPM/TPD, szacunki kosztu DeepSeek i regułę „nie płać za reasoning przy simple/vision”. To wpłynęło na AC-003/AC-007/AC-008.
- **security-review:** wykryto, że `masked_stream` przepuszcza reasoning bez maskowania, a `DeltaCollector` go nie zapisuje; dodano AC-006 i bramkę trial terms. Sprawdzono też brak sekretów w repo i CSP.
- **api-design:** zaprojektowano `reasoning` object, normalizację `reasoning_content`/`reasoning`/`reasoning_details`, nagłówki `X-Versus-Reasoning`, błędy 400/422 i zasadę „nie 200 z pustą odpowiedzią”.
- **accessibility:** zaprojektowano toggle z `aria-pressed`, blok z `aria-expanded`/`aria-controls`, brak `aria-live` na tokenach, 44 px, 320 px, `prefers-reduced-motion`, test axe.
- **council:** trzy niezależne głosy (Skeptic, Pragmatist, Critic) zmieniły rekomendację z „Super/Ultra first” na „Groq first, NVIDIA gate”. Głosy i dissent są w sekcji 10.

Nie używano `documentation-lookup`; dokumentacja dostawców była dostępna publicznie i wystarczająca. Nie używano `frontend-design`; UI jest rozszerzeniem istniejącego systemu, nie nowym projektem wizualnym.

---

## 12. Źródła (data dostępu: 2026-12-10)

- **[S1]** NVIDIA NIM, Nemotron 3 Ultra API reference: `reasoning_effort` none/medium/high, `reasoning_budget`, `reasoning_content`. https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-ultra-550b-a55b-infer
- **[S2]** NVIDIA NIM, Nemotron 3.5 Super VL API reference: `reasoning_effort` none/low/high, `reasoning_content`. https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/apireference
- **[S3]** NVIDIA NIM, Super VL guide: reasoning on by default, `enable_thinking`, nie używać `thinking_token_budget`. https://docs.nvidia.com/nim/large-language-models/2.0.13/get-started/advanced/get-started-nemotron-3.5-super-vl
- **[S4]** NVIDIA NIM, Nemotron 3.5 Bolt E4B API reference: `chat_template_kwargs.enable_thinking`, `reasoning_content`. https://build.nvidia.com/nvidia/nemotron-3.5-bolt-e4b/apireference
- **[S5]** Poolside / NVIDIA, Laguna XS 2.1: `enable_thinking`, `reasoning_content`, 33B/3B, 256K. https://build.nvidia.com/poolside/laguna-xs-2.1/apireference ; https://docs.poolside.ai/api/openai-api-examples
- **[S6]** NVIDIA API Trial Terms of Service (v. 2025-09-19): trial only, no production, content use. https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf
- **[S7]** NVIDIA NIM FAQ: free for prototyping; production requires AI Enterprise; pricing from $4,500/GPU/year. https://docs.api.nvidia.com/nim/docs/product
- **[S8]** DeepSeek Models & Pricing: Flash/V4-Pro, ceny, 1M context, 384K output. https://api-docs.deepseek.com/quick_start/pricing/
- **[S9]** DeepSeek Thinking Mode: `thinking`, `reasoning_effort` low/high/max, `reasoning_content`. https://api-docs.deepseek.com/guides/thinking_mode/
- **[S10]** DeepSeek Open Platform Privacy Policy (2026-11-04/11): dane w Chinach, trening na odidentyfikowanych danych klienta, jeśli umowa nie stanowi inaczej. https://cdn.deepseek.com/policies/zh-CN/deepseek-open-platform-privacy-policy.html
- **[S11]** QwenCloud OpenAI Chat: `enable_thinking`, `thinking_budget`, `reasoning_effort`, `reasoning_content`. https://docs.qwencloud.com/api-reference/chat/openai-chat
- **[S12]** QwenCloud Thinking guide: thinking tokens as output, 60–75% latency reduction when disabled, streaming. https://docs.qwencloud.com/developer-guides/text-generation/thinking
- **[S13]** Groq Rate Limits: Qwen3.8-27B 30 RPM, 1k RPD, 8k TPM, 200k TPD; 429 + `retry-after`. https://console.groq.com/docs/rate-limits
- **[S14]** Groq Reasoning: `reasoning_format=parsed`, `include_reasoning`, `reasoning_effort`, separate `reasoning`. https://console.groq.com/docs/reasoning
- **[S15]** Groq Your Data: no retention by default, 30 days reliability/abuse, ZDR, US. https://console.groq.com/docs/your-data
- **[S16]** OpenRouter Reasoning Tokens: `reasoning` object, `reasoning_details`, max tokens. https://openrouter.ai/docs/guides/best-practices/reasoning-tokens
- **[S17]** OpenRouter Pricing: free 50/day/20 RPM, 25+ free models; paid pass-through + 5.5% credit fee. https://openrouter.ai/pricing
- **[S18]** OpenRouter Data Collection: no training, prompts not stored unless opt-in, provider policies vary. https://openrouter.ai/docs/guides/privacy/data-collection
- **[S19]** Gemini API OpenAI compatibility: `reasoning_effort` mapping, thinking config, limitations. https://aistudio.google.com/docs/openai
- **[S20]** GitHub Models retired 2026-07-30. https://docs.github.com/en/github-models
- **[S21]** Qwen3-4B-GGUF: 4B, Q4_K_M 2.5 GB, thinking/non-thinking. https://huggingface.co/Qwen/Qwen3-4B-GGUF
- **[S22]** Qwen3-1.7B-GGUF: 1.7B, Q8_0 1.83 GB. https://huggingface.co/Qwen/Qwen3-1.7B-GGUF
- **[S23]** LocalModel Qwen3 4B: ~3.8 GB at 4k, ~4.2 GB at 8k (estimate). https://localmodel.run/model/qwen3-4b
- **[S24]** The Local Bench Qwen3 4B: ~4.3 GB at 8k, CPU/GPU speed estimates. https://thelocalbench.com/models/qwen3-4b
- **[S25]** Poolside supported models: Laguna XS 2.1 33B/3B, 256K, reasoning native, FP8 96 GB. https://docs.poolside.ai/get-started/supported-models
- **[S26]** Wewnętrzna analiza Versus: `docs/models/OPENCODE.md` (2026-12-07), `docs/models/PROVIDERS.md` (2026-12-07), `docs/models/CATALOG.md` (2026-12-07). Pomiary DeepSeek/Ultra/Bolt/Super, OpenCode paid.
- **[S27]** Wewnętrzny katalog/pomiary Versus: `docs/models/CATALOG.md`, `docs/models/RESULTS-*.md` (2026-12-07/08); Ultra timeout >240 s, Bolt/Super p50, Laguna p95, zakaz heretic.
- **[S28]** Wewnętrzna analiza Google/Groq: `docs/models/PROVIDERS.md` (2026-12-07); Gemini free tier EEA tylko Paid Services.
- **[S29]** PR #6: `xtools-at/DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic`, 16 GB, candidate. https://github.com/Dremaus/Versus/pull/6
- **[S30]** Council: trzy niezależne głosy (Skeptic/Pragmatist/Critic), sesje z 2026-12-10; wyniki w sekcji 10.

---

## 13. Otwarte pytania

1. Czy `GROQ_API_KEY` jest już ustawiony w środowisku Versus? Tego nie sprawdzano (zakaz czytania env). Jeśli nie, R1 wymaga nowego klucza i przestaje spełniać warunek „bez nowego klucza”.
2. Czy właściciel akceptuje NVIDIA trial wyłącznie do demo, czy chce od razu AI Enterprise/partnera? To decyzja prawna, nie techniczna.
3. Czy reasoning ma być dostępny w profilach usługowych (tokeny aplikacji), czy tylko w czacie użytkownika? Rekomendacja: osobny PR, po DPA.
4. Czy `max_tokens` 4096 można podnieść dla reasoning, czy najpierw zmierzyć koszt/opóźnienie? Rekomendacja: osobny limit `reasoning_max_tokens`, nie globalny.
5. Czy UI ma pokazywać pełny reasoning, czy tylko streszczenie? Rekomendacja: pełny tylko po `textContent`, domyślnie zwinięty; dla NVIDIA trial dodatkowe ostrzeżenie.

## 14. Czego nie zrobiono

- Nie zakładano kont, nie tworzono kluczy, nie włączano płatnych planów.
- Nie wykonywano prawdziwych wywołań API (żadnych testów z kluczami).
- Nie implementowano kodu w tym PR; to dokument decyzyjny. Osobny draft PR z implementacją nie powstał, bo R1 zależy od niepotwierdzonego `GROQ_API_KEY`, a R2 jest trial-only i wymaga najpierw naprawy maskowania/limitów. To świadoma decyzja, nie przeoczenie.
- Nie zmieniano `ci.yml`, nie dodawano zależności, nie ruszano `deploy/`.
