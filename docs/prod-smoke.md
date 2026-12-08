# Produkcyjny smoke test `/versus/`

Skrypt: [`scripts/prod-smoke.sh`](../scripts/prod-smoke.sh). Tylko **odczyt**,
bez tokenów, parowania i zapisu. Wymaga wyłącznie `bash` i `curl`.

## Użycie

```bash
./scripts/prod-smoke.sh
# albo inny adres:
BASE_URL=https://dremauslab.pl/versus ./scripts/prod-smoke.sh
./scripts/prod-smoke.sh https://dremauslab.pl/versus
```

`BASE_URL` może mieć końcowy `/`; skrypt go normalizuje. `robots.txt` jest
sprawdzany pod originem, a `Disallow:` pod ścieżką `BASE_URL`.

Kody wyjścia:

- `0` — wszystkie sprawdzenia PASS,
- `1` — co najmniej jeden FAIL,
- `2` — brak `curl` albo nieprawidłowy `BASE_URL`.

## Co sprawdza

- `GET /` = 200 i HTML zawiera `id="live-region"` oraz `id="skip-link"`.
- CSP: jest `style-src 'self'`, nie ma `'unsafe-inline'`.
- HSTS, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
  `Permissions-Policy` z `camera=()`.
- `GET /v1/booth/health` = 200; JSON zgodny z kontraktem 0.1.1: `status=ok`,
  `service=booth`, opcjonalne `corpus` ∈ `loading|ready|error`; brak ścieżek.
- `GET /v1/github/status` bez tokenu = 401.
- `POST /v1/chat/completions` bez tokenu = 401.
- `robots.txt` = 200, `User-agent: *` i `Disallow:` dla ścieżki Versus.

Każde sprawdzenie wypisuje `PASS`/`FAIL`; na końcu liczba błędów.

## Wynik przeciw produkcji (2026-12-09)

Dla `https://dremauslab.pl/versus` (wdrożenie 0.6.9): **18 PASS, 0 FAIL**.
Health zwrócił `{"status":"ok","service":"booth"}` — produkcja nie ma ustawionego
`EDGE_BOOTH_CORPUS_DIR`, więc opcjonalne `corpus` nie wystąpiło; skrypt akceptuje
oba warianty.

## Shellcheck

Skrypt jest czysty dla `shellcheck` (Docker `koalaman/shellcheck:stable`):

```bash
shellcheck scripts/prod-smoke.sh
```

`ci.yml` ma w `shell-lint` sztywną listę trzech plików z `device/`; bez zmiany
`ci.yml` nie da się dopisać czwartego. Dlatego
`server/tests/test_prod_smoke.py` uruchamia `shellcheck` (i `bash -n`) na
skrypcie w istniejącym CI, w jobie `server-tests`, gdzie `shellcheck` jest
dostępny na `ubuntu-latest`.

## Ograniczenia

- Brak testów logowania, czatu z tokenem, UI w przeglądarce i axe/Lighthouse.
- Brak testów zapisu; skrypt nie tworzy rozmów ani nie zmienia ustawień.
- `robots.txt` jest sprawdzany na originie; dla nietypowego `BASE_URL` trzeba
  mieć odpowiedni `Disallow:`.
