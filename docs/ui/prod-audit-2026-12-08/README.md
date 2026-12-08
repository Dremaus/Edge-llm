# Audyt produkcyjny `/versus/` (2026-12-08)

Zakres: **tylko odczyt** `https://dremauslab.pl/versus/` po wdrożeniu
`0.6.5-b7ac947` (main `b7ac947`). Bez tokenu, bez parowania, bez prawdziwego
NIM. Bez zmian `ci.yml`, API, budki i `repos`; bez nowych zależności w repo.

## Wdrożenie

- `main` = `b7ac947` (PR #20 + #21).
- Statyczne pliki na żywo (`index.html`, `app.js`, `styles.css`,
  `github-access.js`, `manifest.webmanifest`, `sw.js`) mają **identyczny blob
  Git** co `b7ac947` (`git hash-object --path=...`), więc wdrożony jest ten
  commit.
- `/ready` i `/health` = 200; `/v1/github/status`, `/v1/github/repos` i
  `/v1/chat/completions` bez tokenu = **401**.
- Podczas przełączenia wdrożenia na chwilę pojawiło się **502** (Cloudflare,
  ~1 min); kolejne żądania były 200. Audyt wykonano po ustabilizowaniu.

## Zrzuty 375 / 1280 × jasny / ciemny

| Szer. | Motyw | Parowanie | Formularz „Mam już token” |
| --- | --- | --- | --- |
| 375 | ciemny | [pairing](375-dark-pairing.jpg) | [token](375-dark-token.jpg) |
| 375 | jasny | [pairing](375-light-pairing.jpg) | [token](375-light-token.jpg) |
| 1280 | ciemny | [pairing](1280-dark-pairing.jpg) | [token](1280-dark-token.jpg) |
| 1280 | jasny | [pairing](1280-light-pairing.jpg) | [token](1280-light-token.jpg) |

## Wyniki na żywo

| Sprawdzenie | Wynik |
| --- | --- |
| axe WCAG A/AA, 8 widoków (parowanie + token × 4) | **0 naruszeń** |
| Błędy konsoli / strony (z włączonym SW) | **0** |
| Błędy CSP (`securitypolicyviolation`) | **0** |
| Zasoby 404 / nieudane żądania | **0** |
| Poziome przewijanie | **0** |
| Cele < 44 px | **0** |
| `#open-github` bez tokenu | **ukryty** |
| Lighthouse mobile | **100 / 100 / 100 / 63**, LCP 1,0 s, CLS 0, TBT 0 ms |
| Lighthouse desktop 1280 | **97 / 100 / 100 / 63**, LCP 1,0 s, CLS 0 |

SEO = 63 wyłącznie przez `is-crawlable`: `robots.txt` celowo blokuje
`/versus/` (`Disallow: /versus/`). To prywatna aplikacja, nie strona do
indeksowania — nie traktuję tego jako błędu.

Nagłówki UI: CSP `default-src 'self'; script-src 'self'; style-src 'self'
'unsafe-inline'; ...; frame-ancestors 'none'`, HSTS, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, `Permissions-Policy` bez kamery/mikrofonu.
`style-src 'unsafe-inline'` zostaje: arkusz nie ma inline styles w HTML, ale JS
ustawia wysokość composera przez CSSOM; zmiana wymagałaby osobnego testu CSP.

> **Później:** `style-src 'unsafe-inline'` usunięty w `fix/versus-csp-style`.
> Inwentaryzacja i 20 przebiegów Playwright: [../csp-style/README.md](../csp-style/README.md).

## Repozytoria bez zakresu `repos`

- Bez tokenu: `GET /v1/github/status` = **401**, `GET /v1/github/repos` = **401**,
  przycisk `#open-github` ma `hidden`.
- Lokalnie, z tokenem i odpowiedzią **403** (`ownerless` mock): przycisk
  pozostaje ukryty (`403` z `/v1/github/status` → `setGithubButtonVisible(null)`).
- Nie testowano na żywo tokenu zalogowanego urządzenia bez zakresu `repos`
  (wymagałoby parowania) — logika jest pokryta testami #18 i powyższym mockiem.

## Notka profilu (#20)

**Nie dotyczy `/versus/`.** Web jest sparowanym **urządzeniem** (`kind=device`),
a #20 celowo zwraca `notice` tylko tokenom **usługowym** z profilem. Web nie ma
elementu UI na `notice` i nie dostaje go z API. Bez tokenu nie da się sprawdzić
odpowiedzi usługowej na żywo. Lokalnie kontrakt #20 jest zielony: **11 testów
TypeScript** (JSON → `profile.notice` → `X-Versus-Notice`), 427 serwera.
Jeśli notka ma się pojawiać w webie, potrzebna jest decyzja właściciela i zmiana
kontraktu/UI, nie „poprawka” audytu.

## Poprawka w `fix/versus-prod-audit`

Na ekranie parowania link „Przejdź do pola wiadomości” był widoczny dla
klawiatury, ale prowadził do `#input` w ukrytym `#app` (cel niedostępny).
Teraz:

- `#skip-link` ma `hidden` w HTML i jest pokazywany dopiero w `showApp()`;
- `showPairing()` ukrywa go ponownie.

Weryfikacja lokalna po poprawce: **8/8 przebiegów axe 0**, na parowaniu
`skipHidden=true`, w aplikacji `skipHidden=false`, fokus startowy `#pair-code`
(parowanie) / `#input` (aplikacja). Wynik: [`local-post-fix.json`](local-post-fix.json).

Test regresyjny: `server/tests/test_ui_a11y.py` (2 testy statyczne).

## Testy

- **427 serwera** (4 skipped), **10 klienta Python**, **11 TypeScript** — zielone.
- Bez prawdziwego NIM, tokenów, Acera, NVDA/VoiceOver i telefonu.

## Reprodukcja

```bash
npm i playwright axe-core lighthouse
npx playwright install chromium

node docs/ui/prod-audit-2026-12-08/run.mjs https://dremauslab.pl/versus/

# Po poprawce, lokalnie (mock API na 8782):
node docs/ui/prod-audit-2026-12-08/local-post-fix.mjs http://127.0.0.1:8782/

CHROME_PATH=$(node -e "console.log(require('playwright').chromium.executablePath())") \
npx lighthouse "https://dremauslab.pl/versus/" --output=json \
  --output-path=docs/ui/prod-audit-2026-12-08/lighthouse-mobile.json \
  --only-categories=performance,accessibility,best-practices,seo
```

Pliki: [`prod-audit.json`](prod-audit.json), [`lighthouse-mobile.json`](lighthouse-mobile.json),
[`lighthouse-desktop.json`](lighthouse-desktop.json), [`run.mjs`](run.mjs),
[`local-post-fix.mjs`](local-post-fix.mjs).

## Ograniczenia

- Audyt obejmuje **stan bez logowania** (ekran parowania i formularz tokenu);
  czat po zalogowaniu, 429 i ustawienia były testowane w #21 na mocku, nie na
  produkcji.
- Lighthouse mierzy stronę parowania, nie zalogowany czat.
- Brak prawdziwego czytnika ekranu i urządzenia mobilnego.
- `profile.notice` (#20) nie jest widoczne w webie z definicji kontraktu.
