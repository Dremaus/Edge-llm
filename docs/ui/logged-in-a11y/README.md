# Zalogowany czat Versus — axe i Lighthouse (2026-12-08)

Zakres: `server/app/web` na `main` (`1b5d78e`), zalogowany czat z **testowym**
tokenem wstrzykniętym w `localStorage` (`versus.token=test-token`) i mockiem NIM.
Bez prawdziwych tokenów, bez NVIDIA, bez wdrożenia.

## Co uruchomiono

- **Mock API** (`test-server.py`, porty 8780/8781): `/v1/meta`, settings, ready,
  rozmowy, SSE czatu, 429, GitHub status/repos z zakresem i bez.
- **Playwright** (`run.js`): 24 zrzuty i axe.
- **Lighthouse** (mobile dark/light, desktop dark) na zalogowanym pustym stanie
  przez `/seed` (localStorage + redirect), z mockiem.
- Stan „bez zakresu” = poprawny `403` z UI bez przycisku „Repozytoria”; nie ma
  dialogu, bo wejście jest ukryte.

## Zrzuty (375 / 1280 × jasny / ciemny)

| Szer. | Motyw | Pusty | Rozmowa po strumieniu | 429 | Ustawienia | Repozytoria (zakres) | Bez zakresu |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 375 | ciemny | [empty](375-dark-empty.jpg) | [chat](375-dark-conversation.jpg) | [429](375-dark-limit.jpg) | [settings](375-dark-settings.jpg) | [repos](375-dark-repos.jpg) | [none](375-dark-repos-none.jpg) |
| 375 | jasny | [empty](375-light-empty.jpg) | [chat](375-light-conversation.jpg) | [429](375-light-limit.jpg) | [settings](375-light-settings.jpg) | [repos](375-light-repos.jpg) | [none](375-light-repos-none.jpg) |
| 1280 | ciemny | [empty](1280-dark-empty.jpg) | [chat](1280-dark-conversation.jpg) | [429](1280-dark-limit.jpg) | [settings](1280-dark-settings.jpg) | [repos](1280-dark-repos.jpg) | [none](1280-dark-repos-none.jpg) |
| 1280 | jasny | [empty](1280-light-empty.jpg) | [chat](1280-light-conversation.jpg) | [429](1280-light-limit.jpg) | [settings](1280-light-settings.jpg) | [repos](1280-light-repos.jpg) | [none](1280-light-repos-none.jpg) |

## Wyniki

| Sprawdzenie | Wynik |
| --- | --- |
| axe WCAG A/AA, 24 widoki | **0 naruszeń** |
| Poziome przewijanie | **0** |
| Cele < 44 px | **0** |
| Błędy konsoli/strony | **0** (oczekiwany 403 w wariancie bez zakresu nie jest błędem aplikacji) |
| Lighthouse mobile dark | **100 / 100 / 100 / 100**, LCP 1,1 s, CLS 0 |
| Lighthouse mobile light | **100 / 100 / 100 / 100**, LCP 1,1 s, CLS 0 |
| Lighthouse desktop 1280 dark | **87 / 100 / 100 / 100**, LCP 2,1 s, CLS 0,001 |

Pliki: `qa-report.json`, `lighthouse-mobile-dark.json`, `lighthouse-mobile-light.json`,
`lighthouse-desktop-dark.json`.

## Dostępność strumienia (sprawdzone)

- osobny `#live-region` (`role=status`, `aria-live=polite`, `aria-atomic=true`);
  `#messages` nie jest już `aria-live`, więc czytnik nie dostaje każdego chunka;
- mutacje live regionu podczas odpowiedzi: **3** (start, treść, koniec), odpowiedź
  ~338 znaków;
- fokus po wysłaniu: `#stop`; po zakończeniu: `#input`; po „Ponów”: `#stop`;
- **Escape** podczas strumienia zatrzymuje generowanie (`#stop` ukryty, `#send`
  aktywny, komunikat „Zatrzymano generowanie.”);
- kopiowanie odpowiedzi ma `aria-label="Kopiuj odpowiedź"`, kopiowanie kodu
  `aria-label="Kopiuj kod (python)"`;
- `#messages` ma `aria-busy=true` w czasie strumienia;
- dodano `is-empty` od razu w HTML, co usunęło CLS 0,306 na ciemnym motywie
  (Lighthouse przed: 83/CLS 0,306; po: 100/CLS 0).

## Reprodukcja

```bash
npm i playwright axe-core lighthouse
npx playwright install chromium

# Dwa serwery testowe (token test-token, bez sekretow):
python3 docs/ui/logged-in-a11y/test-server.py server/app/web 8780 owner &
python3 docs/ui/logged-in-a11y/test-server.py server/app/web 8781 ownerless &
node docs/ui/logged-in-a11y/run.js

CHROME_PATH=$(node -e "console.log(require('playwright').chromium.executablePath())") \
npx lighthouse "http://127.0.0.1:8780/seed?theme=dark" --output=json \
  --output-path=docs/ui/logged-in-a11y/lighthouse-mobile-dark.json \
  --only-categories=performance,accessibility,best-practices,seo
```

## Ograniczenia

- Mock NIM, nie prawdziwy model; brak pomiaru produkcyjnego.
- Brak prawdziwego czytnika ekranu (NVDA/VoiceOver) i urządzenia mobilnego —
  axe/Lighthouse/Playwright to testy automatyczne.
- Test a11y jest w osobnym workflow `.github/workflows/ui-reflow.yml` (bez zmian `ci.yml`); Lighthouse pozostaje lokalny.
