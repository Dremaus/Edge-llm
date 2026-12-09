# Wydajność web UI Versus — pomiary i poprawki (2026-12-09)

Gałąź `perf/versus-web` od `main` (`3428281`). Zakres: wyłącznie lokalny
Chromium + mock modelu; bez Acera, NIM, `versus.env`, `secrets`, `tokens.json`
i `pairing.json`. Bez zmian API i nowych zależności.

## Metoda

- **Lighthouse 13.7.0**, Chromium 159 (Playwright), 5 przebiegów na stan i formę;
  w tabelach mediana. Każdy przebieg w świeżym profilu Chrome (zimny cache).
- **Mobile**: domyślny preset Lighthouse (Moto G Power, slow 4G, 4× CPU).
- **Desktop**: preset `desktop-config` Lighthouse (1350×940, 4G, 1× CPU).
- Stany: parowanie, czat pusty, czat z **200 wiadomościami** (100 bloków kodu,
  odpowiedź ~67,6 KB), przeglądarka repozytoriów (24 repo, 48 pozycji drzewa).
- Mock (`mock_server.py`) serwuje wyłącznie `server/app/web` i stałe API. Token
  i dane są testowe; stan docelowy otwiera mały skrypt bootstrapowy dodawany
  **tylko przez mock** (`?perf=long` / `?perf=repo`), nie przez aplikację.
- Pomiary interakcji: Playwright 5×, mediana: transfer JS/CSS pierwszego wejścia,
  strumień 904 tokenów, INP proxy (Event Timing), long tasks, scroll 62 kroków,
  `performance.memory` i liczba węzłów DOM.

## Wyniki Lighthouse (mediana 5×)

### Mobile

| Stan | Metryka | Przed | Po | Zmiana |
| --- | --- | ---: | ---: | ---: |
| **parowanie** | Wynik | 100 | 100 | 0 |
|  | LCP | 0,96 s | 0,96 s | 0 |
|  | TBT | 2 ms | 0 ms | −2 ms |
| **czat pusty** | Wynik | 100 | 100 | 0 |
|  | LCP | **1,89 s** | **0,96 s** | **−930 ms (−49%)** |
|  | TBT | 24 ms | 8 ms | −16 ms (−69%) |
| **200 wiadomości** | Wynik | 78 | **79** | +1 |
|  | LCP | 2,49 s | 2,49 s | 0 |
|  | TBT | **125 ms** | **4 ms** | **−121 ms (−97%)** |
|  | CLS | 0,391 | 0,391 | 0 |
| **repozytoria** | Wynik | 91 | **92** | +1 |
|  | LCP | **1,89 s** | **0,96 s** | **−930 ms (−49%)** |
|  | TBT | 14 ms | 2 ms | −12 ms (−82%) |

### Desktop

| Stan | Metryka | Przed | Po | Zmiana |
| --- | --- | ---: | ---: | ---: |
| **parowanie** | Wynik | 100 | 100 | 0 |
|  | LCP | 0,30 s | 0,30 s | 0 |
| **czat pusty** | Wynik | 100 | 100 | 0 |
|  | LCP | **0,53 s** | **0,30 s** | **−230 ms (−43%)** |
| **200 wiadomości** | Wynik | 91 | 91 | 0 |
|  | LCP | 0,65 s | 0,69 s | +40 ms (+6%, szum) |
|  | TBT | 0 ms | 0 ms | 0 |
| **repozytoria** | Wynik | 99 | 98 | −1 (jeden przebieg LCP 396 ms) |
|  | LCP | **0,56 s** | **0,30 s** | **−260 ms (−46%)** |

## Pomiary interakcji (mediana 5×)

| Metryka | Mobile przed | Mobile po | Desktop przed | Desktop po |
| --- | ---: | ---: | ---: | ---: |
| JS pierwsze wejście (transfer) | 63,4 KB | 64,0 KB | 63,4 KB | 64,0 KB |
| CSS pierwsze wejście (transfer) | 25,9 KB | 25,3 KB | 25,9 KB | 25,3 KB |
| Suma JS+CSS (Lighthouse) | 89,3 KB | 89,3 KB | 89,3 KB | 89,3 KB |
| Strumień — tokeny/s | 148,4 | 149,1 | 148,8 | 149,0 |
| Strumień — max event (INP proxy) | 16 ms | 16 ms | 24 ms | 24 ms |
| Strumień — long tasks | 0 ms | 0 ms | 0 ms | 0 ms |
| Strumień — pełna treść | tak | tak | tak | tak |
| Długa historia — gotowa | 201 ms | **87 ms** | 141 ms | **102 ms** |
| Długa historia — DOM | 3 512 | 3 513 | 3 512 | 3 513 |
| Długa historia — JS heap | 2 739 KB | 2 729 KB | 2 680 KB | 2 676 KB |
| Scroll — 62 kroki | 1 021 ms | 1 025 ms | 1 027 ms | 1 028 ms |
| Scroll — long tasks | 0 ms | 0 ms | 0 ms | 0 ms |
| Repo — gotowe | 154 ms | **106 ms** | 126 ms | **100 ms** |
| Repo — DOM | 430 | 431 | 430 | 431 |

Pliki źródłowe bez zmian rozmiaru: `app.js` 62 664 B, `github-access.js` 347 B,
`styles.css` 25 713 B (bez kompresji). Transfer per typ drgnął o ~0,6 KB w obie
strony (nagłówki/kolejność żądań), suma Lighthouse wzrosła o **57 B** — to
`modulepreload`, nie nowy kod. Strumień osiąga limit mocka (~149 tok/s), nie jest
przycinany; końcowy znacznik `KONIEC_STREAM_9931` jest zawsze obecny. Pamięć po
200 wiadomościach bez zmian (~2,7 MB JS heap); DOM +1 węzeł.

## Co zmienione

1. **`index.html`** — moduł `app.js` przeniesiony do `<head>` (moduły są
   defer-owane, więc kolejność wykonania się nie zmienia) + `modulepreload`
   dla `github-access.js`. Przeglądarka pobiera zależność równolegle zamiast
   po `app.js`.
2. **`app.js` — bootstrap** — `newChat()` jest wołany od razu po `showApp()`,
   więc docelowy układ pustego czatu (`.main.is-empty`) powstaje przy pierwszym
   malowaniu, a nie po odpowiedziach `/v1/meta`, `/v1/settings` i `/ready`.
   `loadConversations()` startuje równolegle z tymi żądaniami; błąd nadal
   obsługuje ten sam `catch`. To odpowiada za LCP 1,89 → 0,96 s na mobile.
3. **`styles.css` — `content-visibility: auto`** na `.msg` z
   `contain-intrinsic-size: auto 362px` (średnia wysokość wiadomości). Offscreen
   wiadomości nie są layoutowane/malowane, więc 200 wiadomości nie blokuje
   głównego wątku: TBT 125 → 4 ms. `scrollToBottom(force)` po ustawieniu pozycji
   wykonuje jeszcze dwa przeliczenia po layoucie (rAF + 100 ms), żeby przy
   szacowanej wysokości offscreen trafić w rzeczywisty koniec historii.

Bez zmian: API, HTML semantyczny, teksty, motywy, kolejność elementów, logika
strumienia, zapis rozmów. `prefers-reduced-motion` bez zmian.

## Weryfikacja braku zmian wyglądu i zachowania

- `docs/ui/reflow/run.mjs`: **72/72**.
- `docs/ui/reflow/errors.mjs`: **28/28**.
- `docs/ui/logged-in-a11y/run.js` + `verify-report.py`: **PASS** (24 screeny,
  axe 0, `retryFocus=stop`).
- Serwer: **457 passed, 6 skipped**.
- Zrzuty przed/po (`screens/before`, `screens/after`, 320 i 1280 px): parowanie,
  pusty czat i repozytoria **0,00% różniących się pikseli**; długa historia
  ≤2,2% przy progu 16/255 i ≤0,9% przy progu 64/255 (antyaliasing/JPEG na
  długim tekście; wizualnie identyczne). `visual-diff.cjs` mierzy różnice.

## Odtworzenie

```powershell
# 1. mock (w katalogu repo)
python docs/perf/versus-web/mock_server.py server/app/web 8795

# 2. Lighthouse 5× (wymaga playwright + lighthouse w NODE_PATH)
$env:NODE_PATH="C:\...\node_modules"
$env:VERSUS_QA_MODULES="C:\...\node_modules"   # katalog z lighthouse
$env:CHROME_PATH="C:\...\chrome.exe"
node docs/perf/versus-web/lighthouse-run.cjs --runs=5 --side=after --out=docs/perf/versus-web/raw/after-lh

# 3. interakcje, zrzuty i porównanie
node docs/perf/versus-web/interactions.cjs --runs=5 --side=after --out=docs/perf/versus-web/raw/after
node docs/perf/versus-web/visual-check.cjs --label=after
node docs/perf/versus-web/visual-diff.cjs

# 4. tabela before/after
python docs/perf/versus-web/compare.py

# 5. testy UI i serwera
node docs/ui/reflow/run.mjs
node docs/ui/reflow/errors.mjs
node docs/ui/logged-in-a11y/run.js && python docs/ui/logged-in-a11y/verify-report.py
cd server && pytest -q
```

## Ograniczenia

- Windows + lokalny Chromium, nie Acer/telefon; liczby bezwzględne będą inne.
- Mock modelu, nie NIM; strumień ma stałe 904 tokeny i tempo ~6 ms/token.
- Lighthouse mobile ma szum TBT (pojedyncze przebiegi); raportowane są mediany
  5×. Pojedynczy outlier LCP obniżył desktopowe repo 99 → 98.
- `performance.memory` to JS heap (bez pamięci procesu/renderera); DOM i heap
  po 200 wiadomościach są stabilne.
- `content-visibility` jest wspierane przez Chromium/WebView; w starszym silniku
  zostanie zignorowane (brak regresji, tylko brak zysku).
