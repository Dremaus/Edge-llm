# Versus UI — reflow, 200% tekstu i text-spacing (2026-12-09)

Zakres: `server/app/web` na gałęzi `fix/versus-ui-reflow` od `main`
(`ae18be3`). Test **tylko lokalnie**: mock API, testowy token w pamięci,
bez Acera, bez prawdziwych tokenów i bez `ci.yml`.

## Co uruchomiono

`docs/ui/reflow/run.mjs` — self-contained serwer Node + Playwright, 72 przebiegi:

- szerokości **320** (reflow / 400% zoom) i **1280** CSS px,
- motywy **ciemny/jasny**,
- tryby: **base**, **text200** (dwukrotny rozmiar tekstu przez CSSOM),
  **text-spacing** (WCAG 1.4.12: `line-height:1.5`, `letter-spacing:.12em`,
  `word-spacing:.16em`, `margin-bottom:2em`),
- stany: **parowanie**, **pusty czat**, **czat z długą odpowiedzią i kodem**,
  **ustawienia**, **GitHub z zakresem `repos`**, **GitHub bez zakresu**,
- `prefers-reduced-motion: reduce` w każdym przebiegu.

Testowy CSS text-spacing jest serwowany z tego samego originu, więc CSP
`style-src 'self'` jest zachowane. Skalowanie tekstu używa CSSOM (`element.style`),
a nie atrybutów `style=`/`<style>`.

## Wynik

| Sprawdzenie | Wynik |
| --- | --- |
| Przebiegi | **72/72 PASS** |
| Poziome przewijanie strony | **0** |
| Elementy poza viewportem (poza celowym scrollem kodu) | **0** |
| Cele < 44 px | **0** |
| Fokus niewidoczny | **0** |
| Naruszenia CSP | **0** |
| Błędy konsoli / strony | **0** |
| `prefers-reduced-motion` aktywne | **72/72**, bez animacji > 0.001 s |
| Blok kodu ma własny scroll | **TAK** (długi kod 320+ znaków) |

Raport: [`report.json`](report.json).

## Poprawki

- dialogi ustawień/GitHub: `min-width:0`, `grid-template-columns:
  minmax(0,1fr)`, ograniczenie `select` — przy 200% tekstu długie nazwy modeli
  rozpychały panel poza dialog;
- lista rozmów: `min-width:0` na `.conv-item`/siatce — sidebar nie wychodził
  poza 320 px;
- `.icon-btn`: stałe 44×44 i `flex:0 0 44px` — przy 200% tekstu przycisk
  zamykania zwężał się do 34 px;
- `.skip`: `min-height:44px` i schowanie na `top:-200px` — przy 200% tekstu
  dolna krawędź linku wystawała nad viewport;
- `:focus-visible` dla pól z `outline:none` (`model-select`, `conv-search`,
  textarea, select GitHub) — fokus jest widoczny także przy 320 px;
- topbar: tytuł zawija się przy 320 px zamiast ucinać ellipsisem;
- composer: `min-height: max(44px, 2.9em)` dla textarea i pełna szerokość
  model-pickera przy 320 px — placeholder i nazwa modelu nie są ucinane.

## Reprezentatywne zrzuty (320 px)

| Stan | base ciemny | text200 jasny | spacing jasny |
| --- | --- | --- | --- |
| parowanie | [jpg](320-dark-base-pairing.jpg) | [jpg](320-light-text200-pairing.jpg) | [jpg](320-light-spacing-pairing.jpg) |
| pusty czat | [jpg](320-dark-base-empty.jpg) | [jpg](320-light-text200-empty.jpg) | [jpg](320-light-spacing-empty.jpg) |
| czat + kod | [jpg](320-dark-base-chat.jpg) | [jpg](320-light-text200-chat.jpg) | [jpg](320-light-spacing-chat.jpg) |
| ustawienia | [jpg](320-dark-base-settings.jpg) | [jpg](320-light-text200-settings.jpg) | [jpg](320-light-spacing-settings.jpg) |
| GitHub z zakresem | [jpg](320-dark-base-repos.jpg) | [jpg](320-light-text200-repos.jpg) | [jpg](320-light-spacing-repos.jpg) |
| GitHub bez zakresu | [jpg](320-dark-base-repos-none.jpg) | [jpg](320-light-text200-repos-none.jpg) | [jpg](320-light-spacing-repos-none.jpg) |

Pełny zestaw 72 plików: `docs/ui/reflow/*.jpg` (nazwa:
`<szerokość>-<motyw>-<tryb>-<stan>.jpg`).

## Reprodukcja

```bash
npm i playwright
npx playwright install chromium
node docs/ui/reflow/run.mjs
```

Bez lokalnego `node_modules`:

```powershell
$env:NODE_PATH = "C:\sciezka\do\node_modules"
node docs/ui/reflow/run.mjs
```

## Stany błędów i offline

`docs/ui/reflow/errors.mjs` — 7 stanów × 320/1280 × jasny/ciemny = **28 przebiegów**:

- model **503** (komunikat „Model jest chwilowo niedostępny”, Ponów),
- **timeout** (504/code timeout, „Przekroczono czas oczekiwania”),
- **przerwany strumień** w połowie („Odpowiedź przerwana”, Ponów),
- **401 po odwołaniu tokenu** — powrót do parowania z komunikatem, że wiadomość
  została zachowana; po ponownym połączeniu tekst wraca do composera,
- **403 bez `repos`** — czytelny komunikat „tylko dla właściciela / brak zakresu
  repos”, bez sugerowania awarii,
- **offline** — „Brak połączenia”, po powrocie sieci Ponów działa,
- **pusta historia** — „Historia pojawi się po pierwszej rozmowie.”.

Każdy przebieg sprawdza też: brak „Oops”, polskie komunikaty, `aria-live`,
`role=alert`, przycisk Ponów, brak poziomego przewijania, cele 44 px i CSP.

## CI

Zmiany `docs/ui/logged-in-a11y/test-server.py` i `verify-report.py` również
triggerują workflow.

Workflow [`.github/workflows/ui-reflow.yml`](../../../.github/workflows/ui-reflow.yml)
uruchamia się na `push`/`PR` do `main`, gdy zmienia się `server/app/web/**`
lub `docs/ui/reflow/**`. Używa tymczasowego `test-token` w serwerze testowym
(`docs/ui/logged-in-a11y/test-server.py`), odpala ten test oraz istniejący
`docs/ui/logged-in-a11y/run.js` + `verify-report.py` oraz `errors.mjs`
(stany błędów). Artefakt:
`reflow-report.json`, `a11y-report.json` i kilka zrzutów. Uprawnienia:
`contents: read`.

## Ograniczenia

- 200% tekstu jest symulowane przez podwojenie computed `font-size` (CSSOM),
  a nie przez tryb „text-only zoom” przeglądarki; 400% zoom odpowiada
  viewportowi 320 CSS px.
- Test CSS text-spacing jest celowo agresywny (`!important`); to test
  odporności, nie zmiana produkcyjnego arkusza.
- Brak prawdziwego czytnika ekranu i urządzenia mobilnego.
- Test nie jest w CI (brak zmian `ci.yml`); wyniki są lokalne.
