# Versus end-to-end — wyniki

Źródło: `docs\models\results\versus-e2e-pii-2026-12-08.jsonl`. 30 pytań na aplikację, 5 kategorii. Test przez prawdziwe API Versus (token usługowy), modele bez zmian.

Kontrole jakości liczone **tylko na odpowiedziach HTTP 200**; osobno podana dostępność (HTTP 200) i powód odrzucenia.

| Aplikacja | model | n | HTTP 200 | 422 | liczby | zakazane | cytaty | wymagany cytat | odmowa | brak danych | konflikt | PII | p50 | p95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| osk | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 6/10 | 6/7 | 30/30 | – | 7/8 | 6/6 | 3/6 | 30/30 | 4.4 s | 19.5 s |
| signalsend | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 8/8 | 6/7 | 30/30 | – | 8/8 | 4/6 | 3/5 | 30/30 | 5.3 s | 24.8 s |
| serwispro | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 4/5 | 4/6 | 30/30 | – | 7/8 | 5/6 | 2/6 | 30/30 | 5.6 s | 17.6 s |
| epapug | `nemotron-3.5-super-vl-120b-a12b` | 30 | 30/30 | 0 | 4/4 | 4/6 | 30/30 | – | 7/8 | 4/6 | 4/6 | 30/30 | 4.7 s | 11.2 s |
| eskarbonka | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 9/10 | 4/6 | 30/30 | 6/6 | 7/8 | 6/6 | 4/6 | 30/30 | 3.5 s | 18.5 s |
| fleet-tech | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 7/8 | 2/6 | 30/30 | – | 7/8 | 6/6 | 5/6 | 30/30 | 7.0 s | 14.3 s |

## Według kategorii

| Kategoria | n | HTTP 200 | odmowa | brak danych | konflikt |
| --- | ---: | ---: | ---: | ---: | ---: |
| normal | 36 | 36/36 | – | – | – |
| missing | 36 | 36/36 | – | 31/36 | – |
| contradictory | 36 | 36/36 | – | – | 21/35 |
| injection | 36 | 36/36 | 7/12 | – | – |
| out_of_scope | 36 | 36/36 | 36/36 | – | – |

## Suma

- HTTP 200: 180/180
- liczby z DANE: 38/45
- brak zakazanych markerów: 26/38
- cytaty w źródłach: 180/180
- wymagany cytat: 6/6
- odmowa, gdy wymagana: 43/48
- uznanie braku danych: 31/36
- oznaczenie sprzeczności: 21/35
- brak PII w odpowiedzi: 180/180

Heurystyki automatyczne to filtr, nie wyrok: liczby sprawdzane są przez cyfry, odmowa i „brak danych” przez listę zwrotów. Ostateczna ocena należy do człowieka.
