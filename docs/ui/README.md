# Versus UI refresh — porównanie i dowody QA

Data: **2026-12-07**. Gałąź: `feat/ui-refresh`, baza `2a0a974`.
Zakres: interfejs webowy (`server/app/web`), bez zmian API i bez nowych
zależności. Service worker: `CACHE` podbite z `versus-v1` do `versus-v2`.

- Analiza 17 interfejsów czatu: [COMPARISON.md](COMPARISON.md).
- Zrzuty przed/po: [screenshots](screenshots).
- Wyniki axe: [axe.json](axe.json). Klawiatura: [keyboard.json](keyboard.json).
- Lighthouse: [lighthouse-chat.json](lighthouse-chat.json),
  [lighthouse-pairing.json](lighthouse-pairing.json).
- Układ i cele dotykowe: [layout.json](layout.json).
- Unslop: [unslop-before.txt](unslop-before.txt) (10), [unslop-after.txt](unslop-after.txt) (0).

## Co się zmieniło

1. **Widoczny model, trasa i koszt odpowiedzi.** Każda odpowiedź asystenta ma
   etykiety: model (`X-Versus-Model`), `router: <trasa>` (`X-Versus-Route`),
   liczbę tokenów (`usage` ze strumienia) i czas od wysłania do końca strumienia.
2. **Stan błędu i limitu.** Karta błędu z tytułem („Limit zapytań”, „Brak
   połączenia”, „Model jest chwilowo niedostępny”), komunikatem serwera,
   wskazówką `Retry-After` i przyciskiem **Ponów**. Wpisany tekst wraca do
   composera, a `Ponów` nie dubluje wiadomości.
3. **Bloki kodu.** Etykieta języka, przycisk kopiowania z potwierdzeniem
   („Skopiowano”), `tabindex` na przewijanym bloku. Tabele Markdown renderują się
   jako tabela w kontenerze przewijanym w poziomie, a nie jako linie z pipe.
4. **Mobile.** `safe-area` (góra, dół, boki), `interactive-widget=resizes-content`,
   wysokość `--vvh` z `visualViewport`, cele dotykowe 44 px, brak poziomego
   przewijania na szerokościach 320–1280 px.
5. **Jasny i ciemny motyw** przez `prefers-color-scheme` i tokeny CSS.
   Ciemny wygląd zostaje (te same kolory bazowe, typografia i układ), jasny
   dodaje paletę o kontraście AA. `theme-color` zmienia się z motywem.
6. **Mniej „wygenerowanych” telli** (unslop): etykiety bez tracked caps, brak
   colored glow, brak glass na dwóch powierzchniach, brak pulsujących kropek
   („Pisze…” zamiast animowanych dots), brak podnoszenia kart na hover,
   wskaźnik statusu jako pasek przy tekście, a nie kropka.
7. **Bootstrap nie wyrzuca do parowania przy przejściowym błędzie.** Gdy token
   jest ważny, a `/v1/*` zwróci 429/503, aplikacja zostaje otwarta z komunikatem;
   parowanie pokazuje się tylko bez tokenu albo przy 401.
8. **Zachowane funkcje:** parowanie kodem i tokenem, GitHub (lista, podgląd,
   wstawianie), pliki (obraz, dokument), mostek głosowy APK, eksport Markdown,
   PL/EN w ustawieniach, skrót Ctrl+K, Escape.

## Zrzuty ekranu

Każdy plik to JPEG 84 (zrzuty robione w Chromium 1255, device scale 1).
Motyw jasny w wersji „przed” nie istniał — strona ignorowała
`prefers-color-scheme: light`, co widać na `before-*-light-*`.

| Szerokość | Motyw | Przed | Po |
| --- | --- | --- | --- |
| 375 | ciemny | [welcome](screenshots/before-375-dark-welcome.jpg) · [czat](screenshots/before-375-dark-chat.jpg) · [parowanie](screenshots/before-375-dark-pairing.jpg) | [welcome](screenshots/after-375-dark-welcome.jpg) · [czat](screenshots/after-375-dark-chat.jpg) · [góra czatu](screenshots/after-375-dark-chat-top.jpg) · [strumień](screenshots/after-375-dark-streaming.jpg) · [parowanie](screenshots/after-375-dark-pairing.jpg) |
| 375 | jasny | [welcome](screenshots/before-375-light-welcome.jpg) · [czat](screenshots/before-375-light-chat.jpg) · [parowanie](screenshots/before-375-light-pairing.jpg) | [welcome](screenshots/after-375-light-welcome.jpg) · [czat](screenshots/after-375-light-chat.jpg) · [góra czatu](screenshots/after-375-light-chat-top.jpg) · [strumień](screenshots/after-375-light-streaming.jpg) · [parowanie](screenshots/after-375-light-pairing.jpg) |
| 768 | ciemny | [welcome](screenshots/before-768-dark-welcome.jpg) · [czat](screenshots/before-768-dark-chat.jpg) · [parowanie](screenshots/before-768-dark-pairing.jpg) | [welcome](screenshots/after-768-dark-welcome.jpg) · [czat](screenshots/after-768-dark-chat.jpg) · [góra czatu](screenshots/after-768-dark-chat-top.jpg) · [strumień](screenshots/after-768-dark-streaming.jpg) · [parowanie](screenshots/after-768-dark-pairing.jpg) |
| 768 | jasny | [welcome](screenshots/before-768-light-welcome.jpg) · [czat](screenshots/before-768-light-chat.jpg) · [parowanie](screenshots/before-768-light-pairing.jpg) | [welcome](screenshots/after-768-light-welcome.jpg) · [czat](screenshots/after-768-light-chat.jpg) · [góra czatu](screenshots/after-768-light-chat-top.jpg) · [strumień](screenshots/after-768-light-streaming.jpg) · [parowanie](screenshots/after-768-light-pairing.jpg) |
| 1280 | ciemny | [welcome](screenshots/before-1280-dark-welcome.jpg) · [czat](screenshots/before-1280-dark-chat.jpg) · [parowanie](screenshots/before-1280-dark-pairing.jpg) | [welcome](screenshots/after-1280-dark-welcome.jpg) · [czat](screenshots/after-1280-dark-chat.jpg) · [góra czatu](screenshots/after-1280-dark-chat-top.jpg) · [strumień](screenshots/after-1280-dark-streaming.jpg) · [parowanie](screenshots/after-1280-dark-pairing.jpg) |
| 1280 | jasny | [welcome](screenshots/before-1280-light-welcome.jpg) · [czat](screenshots/before-1280-light-chat.jpg) · [parowanie](screenshots/before-1280-light-pairing.jpg) | [welcome](screenshots/after-1280-light-welcome.jpg) · [czat](screenshots/after-1280-light-chat.jpg) · [góra czatu](screenshots/after-1280-light-chat-top.jpg) · [strumień](screenshots/after-1280-light-streaming.jpg) · [parowanie](screenshots/after-1280-light-pairing.jpg) |

Stan limitu 429 (zachowany tekst, `Retry-After`, „Ponów”):
[375 jasny](screenshots/after-375-light-limit.jpg) ·
[375 ciemny](screenshots/after-375-dark-limit.jpg) ·
[1280 ciemny](screenshots/after-1280-dark-limit.jpg).

## axe (WCAG 2.0/2.1/2.2 A+AA)

9 widoków, **0 naruszeń**. 7 widoków ma jedno „incomplete” `color-contrast`:
axe nie umie policzyć kontrastu na tle gradientowym i wymaga oceny ręcznej.
Dla par kolorów użytych w tekście na gradiencie kontrast policzono ręcznie:
`--dim` #84988c ≈ 6,3:1 na `--bg` i 5,7:1 na `--panel`;
`--muted` #93a79a ≈ 6,9:1 na `--panel`; `--muted` #42544b ≈ 7,4:1 na białym
w motywie jasnym. Wszystkie powyżej 4,5:1.

| Widok | Naruszenia | Zaliczonych reguł |
| --- | --- | --- |
| pairing 1280 ciemny | 0 | 25 |
| pairing 1280 jasny | 0 | 25 |
| pairing 375 jasny | 0 | 25 |
| czat 1280 ciemny | 0 | 32 |
| czat 1280 jasny | 0 | 32 |
| czat 375 jasny | 0 | 32 |
| czat 1280 limit 429 | 0 | 27 |
| GitHub 1280 ciemny | 0 | 16 |
| Ustawienia 1280 jasny | 0 | 16 |

## Klawiatura

13/13 pozycji w [keyboard.json](keyboard.json): fokus startowy na polu kodu,
Shift+Tab do skip linku, skip link → pole wiadomości, Enter wysyła, Enter na
stop zatrzymuje strumień i zachowuje treść, Ctrl+K, historia, GitHub (dialog,
lista, wejście w katalog), kopiowanie kodu, Escape zamyka menu na mobile.

## Lighthouse (mobile, domyślny preset)

| Strona | Performance | Accessibility | Best practices | SEO | LCP | CLS | TBT |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Czat (zalogowany, po odpowiedzi) | 99 | 100 | 100 | 100 | 2,0 s | 0,002 | 0 ms |
| Parowanie | 100 | 100 | 100 | 100 | 1,7 s | 0 | 0 ms |

## Układ

`layout.json`: 4 szerokości (320, 375, 768, 1280) × 2 motywy × 2 stany
(pierwszy ekran, czat) = 16 pomiarów, **0 poziomych przepełnień**.
Na 375 px (czat + otwarty sidebar) **0 celów poniżej 44 px**.

## Unslop

```text
przed: 10 findings in 1 of 4 files (10 minor)
po:    Dr. Unslopovich found nothing in 4 files.
```

Naprawione w `styles.css`: `glow-shadow`, 4× `tracked-caps-label`,
`glass-everywhere`, 2× `status-dot`, `hover-scale`, `decorative-pulse`.
Zmiany dotyczą wyłącznie plików zmienianych w tym PR.

## Testy

- `server`: `270 passed, 4 skipped`.
- `tools/test_bench.py`: `4 passed`.
- `clients/python/tests`: `10 passed`.
- Workflow CI nietknięty.

## Jak odtworzyć

Serwer QA (mock upstreama, żeby nie wołać NIM):

```powershell
$env:EDGE_PROVIDER="ollama"; $env:EDGE_OLLAMA_URL="http://127.0.0.1:8123/v1"
$env:EDGE_TOKENS_FILE="...\server\.data\tokens.json"
$env:EDGE_DB_FILE="...\server\.data\edge.db"
$env:PYTHONPATH="."
python -m uvicorn app.main:create_app --factory --port 8090 --host 127.0.0.1
```

Token: `python -m app.security.tokens add "UI QA" --out ...\.data\qa.token`
(plik jest w `server/.data/`, ignorowany przez git; nie trafia do logów).

Narzędzia QA (playwright-core, axe-core, lighthouse) były uruchamiane
z katalogu tymczasowego poza repozytorium, żeby nie dodawać zależności.
Skrypty: `shots.js`, `shots-before.js`, `shots-limit.js`, `axe.js`,
`keyboard.js`, `layout.js`, `lh-prep.js`. „Przed” serwowane z
`git archive 2a0a974 -- server/app/web` przez lokalny proxy do API na 8090.

## Czego nie sprawdzono

- **Prawdziwej klawiatury ekranowej** na telefonie. `dvh`, `visualViewport`
  i `interactive-widget` są w kodzie, ale zachowanie przy IME i iOS Safari
  trzeba potwierdzić na urządzeniu.
- **Czytnika ekranu** (NVDA/VoiceOver/TalkBack) ręcznie. axe i drzewo
  dostępności są czyste, ale to nie zastępuje przejścia z czytnikiem.
- **Prawdziwego NVIDIA NIM.** Odpowiedzi, tokeny i błędy pochodzą z lokalnego
  mocka zgodnego z OpenAI; mapowanie 429 sprawdzono na poziomie UI przez
  przechwycenie żądania, nie przez realny limit dostawcy.
- **Firefoxa i Safari** oraz APK/WebView. Sprawdzone w Chromium.
- **Trybu ciemnego na OLED/telefonie** pod kątem realnej jasności; kontrast
  policzono, ale nie mierzono na ekranie.
- **Długich rozmów** (setki wiadomości) i zachowania pamięci przy strumieniu.
