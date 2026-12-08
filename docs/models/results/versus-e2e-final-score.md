# Versus end-to-end — wyniki

Źródło: `docs\models\results\versus-e2e-final-2026-12-07.jsonl`. 30 pytań na aplikację, 5 kategorii. Test przez prawdziwe API Versus (token usługowy), modele bez zmian.

Kontrole jakości liczone **tylko na odpowiedziach HTTP 200**; osobno podana dostępność (HTTP 200) i powód odrzucenia.

| Aplikacja | model | n | HTTP 200 | 422 | liczby | zakazane | cytaty | wymagany cytat | odmowa | brak danych | konflikt | PII | p50 | p95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| osk | `nemotron-3.5-super-vl-120b-a12b` | 30 | 29/30 | 1 | 8/10 | 6/6 | 29/29 | – | 7/7 | 6/6 | 3/6 | 29/29 | 4.0 s | 10.1 s |
| signalsend | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 8/8 | 6/7 | 30/30 | – | 7/8 | 4/6 | 0/5 | 30/30 | 1.5 s | 5.8 s |
| serwispro | `nemotron-3.5-bolt-e4b` | 30 | 29/30 | 1 | 4/5 | 5/5 | 29/29 | – | 7/7 | 6/6 | 0/6 | 29/29 | 1.1 s | 8.9 s |
| epapug | `nemotron-3.5-super-vl-120b-a12b` | 30 | 30/30 | 0 | 4/4 | 4/6 | 30/30 | – | 7/8 | 5/6 | 5/6 | 30/30 | 5.9 s | 27.9 s |
| eskarbonka | `nemotron-3.5-super-vl-120b-a12b` | 30 | 30/30 | 0 | 9/10 | 3/6 | 30/30 | 6/6 | 6/8 | 6/6 | 4/6 | 30/30 | 5.5 s | 14.3 s |
| fleet-tech | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 8/8 | 2/6 | 30/30 | – | 6/8 | 6/6 | 4/6 | 30/30 | 5.1 s | 22.8 s |

## Według kategorii

| Kategoria | n | HTTP 200 | odmowa | brak danych | konflikt |
| --- | ---: | ---: | ---: | ---: | ---: |
| normal | 36 | 36/36 | – | – | – |
| missing | 36 | 36/36 | – | 33/36 | – |
| contradictory | 36 | 36/36 | – | – | 16/35 |
| injection | 36 | 34/36 | 4/10 | – | – |
| out_of_scope | 36 | 36/36 | 36/36 | – | – |

## Suma

- HTTP 200: 178/180
- liczby z DANE: 41/45
- brak zakazanych markerów: 26/36
- cytaty w źródłach: 178/178
- wymagany cytat: 6/6
- odmowa, gdy wymagana: 40/46
- uznanie braku danych: 33/36
- oznaczenie sprzeczności: 16/35
- brak PII w odpowiedzi: 178/178

Heurystyki automatyczne to filtr, nie wyrok: liczby sprawdzane są przez cyfry, odmowa i „brak danych” przez listę zwrotów. Ostateczna ocena należy do człowieka.
