# Redakcja sekretów — pokrycie i poprawki (2026-12-09)

Gałąź `docs/versus-pairing-bug-redact` od `main` (`1e0a240`). `redact.py`
**80% → 100%** (statement/branch). Bez nowych zależności runtime i bez zmian
`ci.yml`.

## Co sprawdzone

Testy `server/tests/test_redact_coverage.py` pokrywają:

- nagłówki `Authorization`: `Basic`, `Bearer` (krótki i długi), `Digest`;
- tokeny w URL/query: `token`, `access_token`, `refresh_token`, `api_key`,
  surowy `vs_...`;
- JSON z sekretami, także klucze w cudzysłowach i zagnieżdżone;
- tekst wielolinijkowy i unicode (`hasło`, polskie znaki);
- `mask_content` / `mask_content_pii` dla stringów, list, części tekstowych
  i wartości nie-tekstowych;
- granice walidatorów IBAN/REGON i puste wejścia.

## Znalezione realne błędy

1. **`Authorization: Basic ...` i krótki `Bearer ...` nie były maskowane** —
   wzorzec `Bearer` wymagał 20+ znaków, a `Basic` nie był obsługiwany wcale.
   Dodany `_AUTH_HEADER` maskuje całą wartość nagłówka niezależnie od schematu.
2. **JSON `{"token":"..."}` nie był maskowany** — `_ASSIGNMENT` nie dopuszczał
   cudzysłowu zamykającego klucz przed dwukropkiem. Teraz klucz może być w
   cudzysłowie, a cudzysłowy wartości są zachowane (wynik pozostaje poprawnym
   JSON-em).
3. **`access_token` / `refresh_token` w query nie były maskowane** — `\btoken\b`
   nie łapał części po `_`. Dodane warianty kluczy.
4. **Surowy token urządzenia `vs_...` nie był maskowany** — dodany wzorzec.
5. Przy pierwszej wersji poprawki regex zjadał resztę query po `&`; test
   `test_tokens_in_url_and_query_are_masked` to wykrył i wymusił zatrzymanie
   wartości na `&`.

Wszystkie poprawki są w `server/app/security/redact.py`; poza tym tylko testy.

## Wynik

- `app/security/redact.py`: **100%** (0 missed, 0 partial branch).
- `app/security` łącznie: **95%**.
- Pełny zestaw: **452 passed, 6 skipped** lokalnie.
- Bez zmian API, budki, `repos`, `ci.yml` i Caddy.

## Audyt tokenów (2026-12-09)

- `redact_log_line` przepuszcza **tylko** czystą linię
  `token-audit event=redeem id=… device="…" scopes=… source=…`; jeśli
  `mask_secrets` zmieniłby choć jeden znak, cała linia jest maskowana.
- `sha256=…` jest maskowane jak każdy inny sekret.
- Testy: linia bezpieczna przechodzi bez zmian, linia z hashem/sekretem
  lub podrobioną nazwą jest maskowana. Pełny zestaw: **457 passed, 6 skipped**.
