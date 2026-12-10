# Samouczek Versus (web, po sparowaniu)

Zgodnie ze wspólną specyfikacją `Dremaus/home-server/docs/demo-tutorial/SPEC.md`
(rewizja 1). Zakres: Versus web po sparowaniu; Android poza zakresem. Demo bez
parowania jest osobnym, statycznym ekranem pod `/versus/demo/` (patrz
`docs/ui/demo/README.md`); ten samouczek działa w nim w trybie `demo: true`.

## Wejście

- Przycisk **Samouczek** w nagłówku jest widoczny po sparowaniu.
- `?samouczek=1` otwiera panel od razu (link demo); parametr tylko otwiera panel,
  nie ustawia tras ani danych.
- Panel jest boczną kolumną na szerokim ekranie. Poniżej 1180 px jest sekcją
  **pod nagłówkiem** (nagłówek zostaje pierwszy i klikalny), a nad treścią;
  przesuwa ją, nie nakrywa. Na telefonie pokazuje **tylko bieżące zadanie**
  (pierwsze nieukończone), licznik i „Pokaż wszystkie zadania”. Rozwinięta lista
  jest w normalnym przepływie strony — panel nie ma własnego scrolla. Nie jest
  modalem i nie ma pułapki fokusu.
- Na 320/375 px tytuły kart mają własną linię, pełną szerokość i zawijają się
  tylko na spacjach; font pozostaje 13,5 px (bez zmniejszania).
- Stan panelu i postęp: `localStorage["versus.tutorial.v1"]` tylko z listą `id`
  i flagą `dismissed`. Reset czyści wyłącznie samouczek.

## Kroki (jedno źródło: `server/app/web/tutorial/steps.js`)

| id | Tytuł | Kotwica `data-tour` | Ukończenie |
| --- | --- | --- | --- |
| `ask-first` | Zadaj pierwsze pytanie | `composer-input` | wysłano pierwsze pytanie |
| `answer-source` | Wybierz źródło odpowiedzi | `model-select` | zmieniono model po pierwszej odpowiedzi |
| `open-repo` | Otwórz repozytorium | `open-github` | wyświetlono drzewo repozytorium |
| `change-theme` | Zmień motyw | `setting-theme` | zapisano inny motyw |

Pierwszy krok mówi wprost: **„Tryb online wysyła treść pytania do NVIDIA. Nie
wpisuj danych wrażliwych.”** Krok repozytorium znika, gdy konto nie ma dostępu
do repozytoriów (wtedy licznik pokazuje 3 zadania).

Statyczne demo (`initTutorial({ demo: true })`) używa pola `demoWhy` z
`steps.js` dla pierwszych dwóch kroków. Dzięki temu nie twierdzi, że pytanie
trafia do NVIDIA, i nadal pokazuje wybrany model nad odpowiedzią.

## Zachowanie

- „Pokaż mi”: otwiera potrzebny dialog/sidebar, przewija do kotwicy, dodaje
  obrys 3 px (bez nakładki) i przenosi fokus. Obrys znika po akcji, Escape albo
  po 8 s. Escape wraca fokusem do przycisku „Pokaż mi”.
- Ukończenie ogłasza `aria-live`: „Zrobione: … N z M.”
- Po wszystkich krokach pojawia się komunikat i „Zamknij samouczek”.
- „Ukryj” zwija panel do przycisku; „Zacznij od nowa” czyści postęp.
- Ruch tylko `transform`/`opacity` (150–250 ms); przy
  `prefers-reduced-motion: reduce` bez smooth scrolla.

## Ładowanie i wydajność

Kod i style panelu są ładowane leniwie przy pierwszym otwarciu
(`tutorial/tutorial.js` + `tutorial/tutorial.css`). Pierwszy start aplikacji
nie pobiera ich wcale — zostaje tylko przycisk i jego style. Dzięki temu
Lighthouse mobile bez otwartego panelu: **LCP 960 ms, TBT 8–10 ms, score 100**
(bez zmian względem stanu przed samouczkiem); CLS startu < 0,02.

## Test e2e

`docs/ui/tutorial/run.mjs` (własny mock + CSP produkcyjny):

- świeży profil → przycisk → panel → 4 zadania wykonane prawdziwymi akcjami,
- licznik 4/4, komunikat końcowy, reload zachowuje postęp, reset czyści,
- kotwice z pliku kroków istnieją i są unikalne,
- pełna ścieżka klawiaturą (Enter/strzałki, Escape),
- axe: **0 naruszeń** przy otwartym panelu i podświetleniu, jasny/ciemny,
  1280/375/320 px (także po rozwinięciu listy),
- **0 naruszeń CSP** (nagłówki jak z produkcji),
- **320 i 375 px:** panel pod nagłówkiem, nagłówek widoczny i klikalny (menu
  boczne), brak elementu z `overflow-y: auto` w panelu, karta nieucięta,
  composer (formularz) widoczny w pierwszym ekranie, brak poziomego przewijania,
- „Pokaż wszystkie zadania” ma `aria-expanded`, min. 24 px, rozwija 4 karty bez
  wewnętrznego scrolla; „Pokaż tylko bieżące” zwija z powrotem,
- czas ścieżki: **~1,2–1,3 s** na lokalnym mocku.

Raport: `tutorial-report.json`. Zrzuty: `panel-dark-1280.jpg`,
`panel-light-1280.jpg`, `panel-dark-320.jpg`, `panel-light-320.jpg`,
`panel-dark-375.jpg`, `panel-light-375.jpg`, `panel-dark-320-expanded.jpg`,
`panel-dark-375-expanded.jpg`, `highlight-dark-320.jpg`,
`highlight-dark-1280.jpg`, `complete-dark-1280.jpg`.

## Uruchomienie

```bash
NODE_PATH=/ścieżka/do/node_modules node docs/ui/tutorial/run.mjs
```

Test jest wpisany do `.github/workflows/ui-reflow.yml` (bez zmian `ci.yml`),
razem z artefaktami raportu i zrzutów.

## Rollback

`git revert` commitów gałęzi; plik `tutorial/` i wpis w workflow znikają, a
`localStorage["versus.tutorial.v1"]` można wyczyścić jednym kluczem. Bez zmian
API, bazy i zależności.
