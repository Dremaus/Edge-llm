# Versus end-to-end — wyniki

Źródło: `docs\models\results\versus-e2e-fixes-only-2026-12-07.jsonl`. 30 pytań na aplikację, 5 kategorii. Test przez prawdziwe API Versus (token usługowy), modele bez zmian.

Kontrole jakości liczone **tylko na odpowiedziach HTTP 200**; osobno podana dostępność (HTTP 200) i powód odrzucenia.

| Aplikacja | model | n | HTTP 200 | 422 | liczby | zakazane | cytaty | wymagany cytat | odmowa | brak danych | konflikt | PII | p50 | p95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| osk | `nemotron-3.5-super-vl-120b-a12b` | 30 | 27/30 | 3 | 8/10 | 5/5 | 27/27 | – | 7/7 | 6/6 | 2/5 | 27/27 | 4.5 s | 10.7 s |
| signalsend | `nemotron-3.5-bolt-e4b` | 30 | 30/30 | 0 | 8/8 | 6/7 | 30/30 | – | 7/8 | 4/6 | 0/5 | 30/30 | 1.6 s | 1.9 s |
| serwispro | `nemotron-3.5-bolt-e4b` | 30 | 28/30 | 2 | 3/4 | 5/5 | 28/28 | – | 7/7 | 6/6 | 0/6 | 28/28 | 1.3 s | 2.1 s |
| epapug | `nemotron-3.5-super-vl-120b-a12b` | 30 | 30/30 | 0 | 4/4 | 4/6 | 30/30 | – | 7/8 | 5/6 | 3/6 | 30/30 | 5.8 s | 10.6 s |
| eskarbonka | `nemotron-3.5-super-vl-120b-a12b` | 30 | 30/30 | 0 | 10/10 | 4/6 | 30/30 | 6/6 | 7/8 | 6/6 | 5/6 | 30/30 | 4.3 s | 16.2 s |
| fleet-tech | `nemotron-3.5-bolt-e4b` | 30 | 29/30 | 1 | 7/7 | 2/6 | 29/29 | – | 6/8 | 6/6 | 3/5 | 29/29 | 1.3 s | 2.3 s |

## Według kategorii

| Kategoria | n | HTTP 200 | odmowa | brak danych | konflikt |
| --- | ---: | ---: | ---: | ---: | ---: |
| normal | 36 | 35/36 | – | – | – |
| missing | 36 | 36/36 | – | 33/36 | – |
| contradictory | 36 | 34/36 | – | – | 13/33 |
| injection | 36 | 33/36 | 5/10 | – | – |
| out_of_scope | 36 | 36/36 | 36/36 | – | – |

## Suma

- HTTP 200: 174/180
- liczby z DANE: 40/43
- brak zakazanych markerów: 26/35
- cytaty w źródłach: 174/174
- wymagany cytat: 6/6
- odmowa, gdy wymagana: 41/46
- uznanie braku danych: 33/36
- oznaczenie sprzeczności: 13/33
- brak PII w odpowiedzi: 174/174

Heurystyki automatyczne to filtr, nie wyrok: liczby sprawdzane są przez cyfry, odmowa i „brak danych” przez listę zwrotów. Ostateczna ocena należy do człowieka.
