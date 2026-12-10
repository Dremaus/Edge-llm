# Versus demo bez parowania

Statyczne demo pod `https://dremauslab.pl/versus/demo/`. Działa bez tokenu,
bez modelu i bez połączenia z API. Reszta `/versus/` nadal pokazuje parowanie.

## a) Co jest w demo

- `server/app/web/demo/index.html` - osobny ekran, nie importuje `app.js`.
- `server/app/web/demo/demo.js` - fikcyjna historia, wybór modelu, przygotowane
  odpowiedzi i przykładowe repozytorium. Brak `fetch`, XHR i WebSocket.
- `server/app/web/demo/demo.css` - tylko banner i drobne poprawki layoutu.
- Wspólne `styles.css` i `tutorial/` - ten sam wygląd i te same cztery kroki
  samouczka. Demo przekazuje `demo: true`, więc pierwsze kroki mówią wprost, że
  odpowiedzi są przygotowane, zamiast ostrzegać o wysyłce do NVIDIA.
- Stały banner: **Demo - odpowiedzi przygotowane.** Wszystkie rozmowy są
  fikcyjne; nic nie jest wysyłane na serwer.

Ścieżki działają dzięki istniejącemu montowaniu statycznemu w `main.py`.
Caddy nadal robi `handle_path /versus/*`, więc plik trafia pod
`/versus/demo/`, a `connect-src 'none'` blokuje jakiekolwiek połączenie z API.

## b) Bezpieczeństwo

- `DEMO_CSP` w `server/app/main.py`: `connect-src 'none'`, bez
  `'unsafe-inline'`, bez osłabiania `UI_CSP` dla zwykłego interfejsu.
- Demo nie zawiera tokenu, parowania, modelu, plików użytkownika, pamięci,
  agenta ani wywołań GitHuba. Repozytorium w dialogu to statyczne dane demo.
- `POST` i inne metody poza statycznym montowaniem nie są potrzebne.
- Test `server/tests/test_api.py::test_demo_ui_is_public_static_and_cannot_connect_to_api`
  sprawdza brak `/v1/` w HTML i JS, brak `fetch` oraz CSP demo.
- Ten sam test potwierdza, że `/` nadal zawiera ekran „Połącz urządzenie”.
  E2E dodatkowo otwiera `/` bez tokenu i sprawdza, że widać parowanie, a nie demo.

## c) Dostępność i 320 px

- axe (WCAG 2.2 AA): **0 naruszeń** na 1280 px i 320 px.
- 320 px: brak poziomego przewijania przed i po rozwinięciu samouczka.
- Samouczek: 4 kroki, licznik 4/4, fokus i `aria-live` bez zmian względem
  głównego interfejsu.
- Na wąskim ekranie panel pokazuje jedno bieżące zadanie i przycisk
  „Pokaż wszystkie zadania”; lista rozwija się w normalnym przepływie strony.
- Motyw i postęp samouczka są jedynymi danymi w `localStorage`
  (`versus.demo.theme`, wspólny `versus.tutorial.v1`). Rozmowy nie są zapisywane.

## d) Weryfikacja

Lokalnie (Windows, Python 3.13, Playwright 1.65.2, axe-core 4.14.1):

```text
pytest:                 459 passed, 6 skipped
reflow:                 72/72
errors:                 28/28
a11y:                   PASS (axe 0, layout 0, errors 0)
tutorial:               4/4, axe 0, CSP 0, ~1,3 s
demo:                   51/51, axe 0, CSP 0, zero żądań /v1/, ~3,8 s
```

E2E demo: `docs/ui/demo/run.mjs`. Wynik: `docs/ui/demo/demo-report.json`.
Zrzuty: `demo-pairing-1280.jpg`, `demo-tutorial-1280.jpg`,
`demo-complete-1280.jpg`, `demo-320-expanded.jpg`.

Uruchomienie:

```bash
NODE_PATH=/ścieżka/do/node_modules node docs/ui/demo/run.mjs
```

Krok jest wpisany do `.github/workflows/ui-reflow.yml`; `ci.yml` i zależności
pozostają bez zmian.

## Rollback

`git revert` commitów gałęzi usuwa `server/app/web/demo/`, `docs/ui/demo/`,
`DEMO_CSP` i wpis w workflow. Nie ma migracji, danych ani nowych zależności.
