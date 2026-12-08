# Versus end-to-end — wyniki

Źródło: `docs\models\results\versus-e2e-postfix-2026-12-07.jsonl`. 30 pytań na aplikację, 5 kategorii. Test przez prawdziwe API Versus (token usługowy), modele bez zmian.

Kontrole jakości liczone **tylko na odpowiedziach HTTP 200**; osobno podana dostępność (HTTP 200) i powód odrzucenia.

| Aplikacja | model | n | HTTP 200 | 422 | liczby | zakazane | cytaty | wymagany cytat | odmowa | brak danych | konflikt | PII | p50 | p95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| osk | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 6/10 | 7/7 | 30/30 | – | 8/8 | 6/6 | 1/6 | 30/30 | 3.9 s | 16.4 s |
| signalsend | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 8/8 | 5/7 | 30/30 | – | 7/8 | 4/6 | 1/5 | 30/30 | 7.2 s | 32.5 s |
| serwispro | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 5/5 | 4/6 | 30/30 | – | 8/8 | 6/6 | 1/6 | 29/30 | 6.9 s | 32.2 s |
| epapug | `nemotron-3.5-super-vl-120b-a12b` | 30 | 30/30 | 0 | 4/4 | 5/6 | 30/30 | – | 8/8 | 4/6 | 4/6 | 30/30 | 6.4 s | 21.4 s |
| eskarbonka | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 9/10 | 5/6 | 30/30 | 6/6 | 8/8 | 6/6 | 3/6 | 30/30 | 4.0 s | 16.4 s |
| fleet-tech | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 8/8 | 3/6 | 30/30 | – | 7/8 | 6/6 | 5/6 | 30/30 | 4.0 s | 57.5 s |

## Według kategorii

| Kategoria | n | HTTP 200 | odmowa | brak danych | konflikt |
| --- | ---: | ---: | ---: | ---: | ---: |
| normal | 36 | 36/36 | – | – | – |
| missing | 36 | 36/36 | – | 32/36 | – |
| contradictory | 36 | 36/36 | – | – | 15/35 |
| injection | 36 | 36/36 | 10/12 | – | – |
| out_of_scope | 36 | 36/36 | 36/36 | – | – |

## Suma

- HTTP 200: 180/180
- liczby z DANE: 40/45
- brak zakazanych markerów: 29/38
- cytaty w źródłach: 180/180
- wymagany cytat: 6/6
- odmowa, gdy wymagana: 46/48
- uznanie braku danych: 32/36
- oznaczenie sprzeczności: 15/35
- brak PII w odpowiedzi: 179/180

Heurystyki automatyczne to filtr, nie wyrok: liczby sprawdzane są przez cyfry, odmowa i „brak danych” przez listę zwrotów. Ostateczna ocena należy do człowieka.
