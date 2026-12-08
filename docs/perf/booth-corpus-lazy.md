# Leniwe ładowanie korpusu budki (2026-12-09)

Gałąź `perf/booth-corpus-lazy` od `main` (`e20f5e2`). Zakres: tylko
`server/app` i kontrakt health; bez `ci.yml`, API czatu, `repos` i Caddy.

## Problem

`BoothCorpus.load()` wykonywał się w `create_app`, więc każdy start kontenera
budował indeks przed pierwszym `/ready`. Przy dużym korpusie ePapug to koszt
niezależny od czatu `/versus/`.

## Zmiana

- `LazyBoothCorpus` (`server/app/booth_lazy.py`) ładuje korpus **raz**, pod
  `threading.Lock`, w tle po utworzeniu aplikacji albo przy pierwszym zapytaniu
  budki, jeśli wątek jeszcze nie skończył.
- `create_app` nie wywołuje `BoothCorpus.load`; tworzy cienkie
  `LazyBoothService` dla profili booth/web.
- `/ready` nie czeka na korpus.
- `/v1/booth/health` dodaje opcjonalne `corpus: loading|ready|error` tylko gdy
  `EDGE_BOOTH_CORPUS_DIR` jest ustawiony. Bez ścieżek i bez szczegółów błędu.
- Kontrakt `docs/contracts/versus-booth.yaml` 0.1.1: pole opcjonalne,
  `additionalProperties: false` nadal obowiązuje.

## Pomiary

Lokalny Python 3.12 (nie Docker), 2000 syntetycznych aktów po jednym segmencie:

| Metryka | Przed | Po |
| --- | --- | --- |
| `create_app` z korpusem | **465 ms** | **64 ms** |
| pierwsze `/ready` | 27 ms | 39 ms |
| `create_app` + pierwsze `/ready` | **492 ms** | **103 ms** |
| health po starcie | brak pola | `corpus: "loading"` → `ready` |
| ładowanie korpusu | w `create_app` | w tle / pierwszym zapytaniu |

Test `test_large_corpus_does_not_delay_ready_and_first_lookup_works` używa 400
aktów i sztucznego opóźnienia `load` 1 s: `/ready` nadal < 1 s, health przechodzi
`loading → ready`, a pierwsze `/v1/booth/lookup` zwraca 200.

Test `test_corpus_loads_once_for_concurrent_requests` uruchamia 8 równoległych
wywołań; loader jest wołany **raz**, wszystkie dostają ten sam `BoothService`.

## Zachowanie i ograniczenia

- Korpus jest read-only; błąd ładowania daje `corpus: "error"` i 503 przy
  zapytaniu, bez ujawniania ścieżki.
- Pierwsze zapytanie budki może poczekać na load, jeśli wątek tła jeszcze nie
  skończył; równoległe zapytania czekają na ten sam lock.
- Nie zmieniono modeli, progów, walidacji cytatów ani odpowiedzi kontraktu
  `lookup`.
- Pomiary są lokalne; Acer może mieć wolniejszy dysk, ale `/ready` nie zależy
  już od rozmiaru korpusu.
