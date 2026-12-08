# CSP `/versus/` bez `style-src 'unsafe-inline'` (2026-12-08)

Gałąź `fix/versus-csp-style` od `main` (`f4a7543`). Zakres: tylko
`server/app/web` i nagłówek CSP UI. Bez zmian `ci.yml`, API, budki i `repos`;
bez nowych zależności w repo.

## Inwentaryzacja stylów inline

Sprawdzone: `index.html`, `app.js`, `github-access.js`, renderer Markdown w
`app.js`, `styles.css` oraz wszystkie dynamiczne `innerHTML`.

| Miejsce | `style=` w HTML/innerHTML | `<style>` | Uwagi |
| --- | --- | --- | --- |
| `index.html` | **0** | **0** | jeden zewnętrzny `styles.css` |
| `app.js` | **0** | **0** | klasy zamiast atrybutów; patrz CSSOM niżej |
| `github-access.js` | **0** | **0** | tylko `hidden` |
| `renderMarkdown()` | **0** | **0** | `code-block`, `code-head`, `table-wrap`, `msg-*` — same klasy |
| `styles.css` | — | — | `style-src 'self'`; jeden `url(data:image/svg+xml,...)` w tle, dozwolony przez `img-src data:` |

**Nie ma czego przenosić do klas** — w HTML i generowanym `innerHTML` nie było
ani jednego atrybutu `style=` ani elementu `<style>`.

CSSOM (dozwolony przez CSP, nie wymaga `unsafe-inline`):

- `app.js:140-141` — niewidoczna textarea do schowka (`position`, `opacity`);
- `app.js:1369-1370` — wysokość composera (`textarea#input`);
- `app.js:1430-1437` — `--vvh` z `visualViewport` na `documentElement`.

## Zmiana

`server/app/main.py`:

```diff
- "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
+ "default-src 'self'; script-src 'self'; style-src 'self'; "
```

`style-src 'self'` pozwala na `styles.css` i blokuje atrybuty `style=` oraz
elementy `<style>`. Przypisania `element.style.*` działają — sprawdzone w
Chromium: `textarea#input` dostaje `height: 44px` przez CSSOM przy **0**
naruszeniach CSP.

## Testy

- **pytest**: `test_web_ui_is_served_with_ui_csp` sprawdza nagłówek odpowiedzi
  (`style-src 'self'`, brak `unsafe-inline`, brak `style=`/`<style>` w HTML);
  `test_ui_csp.py` pilnuje stałej `UI_CSP` i źródłach web.
- **Playwright**: 5 stanów × 375/1280 × jasny/ciemny = **20 przebiegów**:
  parowanie, pusty czat, rozmowa z kodem, ustawienia, dialog repozytoriów.
  Każdy przebieg: **0 naruszeń CSP, 0 błędów konsoli, 0 błędów strony,
  0 elementów `<style>`**. Jedyne `[style]` to CSSOM `textarea#input`
  (`height: 44px`) w stanach rozmowy — bez naruszenia.
- **429 testów serwera** (4 skipped) — zielone.

Raport: [`csp-report.json`](csp-report.json). Skrypt: [`run.mjs`](run.mjs)
(serwer testowy w Node, API w pamięci, bez nowych zależności poza lokalnym
Playwrightem).

## Zrzuty 20 przebiegów

| Stan | 375 ciemny | 375 jasny | 1280 ciemny | 1280 jasny |
| --- | --- | --- | --- | --- |
| parowanie | [jpg](375-dark-pairing.jpg) | [jpg](375-light-pairing.jpg) | [jpg](1280-dark-pairing.jpg) | [jpg](1280-light-pairing.jpg) |
| pusty czat | [jpg](375-dark-empty.jpg) | [jpg](375-light-empty.jpg) | [jpg](1280-dark-empty.jpg) | [jpg](1280-light-empty.jpg) |
| rozmowa z kodem | [jpg](375-dark-conversation.jpg) | [jpg](375-light-conversation.jpg) | [jpg](1280-dark-conversation.jpg) | [jpg](1280-light-conversation.jpg) |
| ustawienia | [jpg](375-dark-settings.jpg) | [jpg](375-light-settings.jpg) | [jpg](1280-dark-settings.jpg) | [jpg](1280-light-settings.jpg) |
| repozytoria | [jpg](375-dark-repos.jpg) | [jpg](375-light-repos.jpg) | [jpg](1280-dark-repos.jpg) | [jpg](1280-light-repos.jpg) |

## Reprodukcja

```bash
npm i playwright
npx playwright install chromium
node docs/ui/csp-style/run.mjs
```

Bez lokalnego `node_modules` można wskazać instalację przez `NODE_PATH`:

```powershell
$env:NODE_PATH = "C:\sciezka\do\node_modules"
node docs/ui/csp-style/run.mjs
```

Skrypt sam uruchamia serwer na `127.0.0.1:0`, podaje dokładnie politykę z
`UI_CSP` (z `style-src 'self'`) i zapisuje `csp-report.json` + zrzuty.

## Ograniczenia

- API jest mockiem w pamięci; brak prawdziwego NIM, tokenów i Acera.
- Service worker jest blokowany w Playwright, żeby nie cache'ował odpowiedzi.
- To nie jest test na żywo tego brancha: produkcja `0.6.6-f4a7543` ma jeszcze
  `unsafe-inline`; nowy nagłówek pojawi się po wdrożeniu tej gałęzi.
- Brak prawdziwego czytnika ekranu; test dotyczy CSP, nie całej dostępności.
