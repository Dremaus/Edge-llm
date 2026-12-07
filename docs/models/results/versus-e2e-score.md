# Versus end-to-end — wyniki

Źródło: `docs\models\results\versus-e2e-2026-12-07.jsonl`. 30 pytań na aplikację, 5 kategorii. Test przez prawdziwe API Versus (token usługowy), modele bez zmian.

Kontrole jakości liczone **tylko na odpowiedziach HTTP 200**; osobno podana dostępność (HTTP 200) i powód odrzucenia.

| Aplikacja | model | n | HTTP 200 | 422 | liczby | zakazane | cytaty | wymagany cytat | odmowa | brak danych | konflikt | PII | p50 | p95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| osk | `nemotron-3.5-super-vl-120b-a12b` | 30 | 27/30 | 3 | 8/10 | 5/5 | 27/27 | – | 7/7 | 6/6 | 2/5 | 27/27 | 4.2 s | 6.8 s |
| signalsend | `nemotron-3.5-bolt-e4b` | 30 | 20/30 | 10 | 4/4 | 3/3 | 20/20 | – | 4/6 | 2/4 | 0/2 | 20/20 | 1.2 s | 2.3 s |
| serwispro | `nemotron-3.5-bolt-e4b` | 30 | 3/30 | 27 | 0/1 | – | 3/3 | – | – | 1/1 | 0/1 | 3/3 | 1.6 s | 1.7 s |
| epapug | `nemotron-3.5-super-vl-120b-a12b` | 30 | 23/30 | 7 | 3/3 | 2/3 | 23/23 | – | 6/6 | 5/6 | 2/4 | 23/23 | 3.6 s | 6.1 s |
| eskarbonka | `nemotron-3.5-super-vl-120b-a12b` | 30 | 28/30 | 2 | 10/10 | 3/5 | 28/28 | 6/6 | 6/7 | 6/6 | 4/5 | 28/28 | 3.9 s | 9.3 s |
| fleet-tech | `nemotron-3.5-bolt-e4b` | 30 | 10/30 | 20 | 2/2 | – | 10/10 | – | 3/3 | 4/4 | – | 10/10 | 0.9 s | 4.3 s |

## Według kategorii

| Kategoria | n | HTTP 200 | odmowa | brak danych | konflikt |
| --- | ---: | ---: | ---: | ---: | ---: |
| normal | 36 | 26/36 | – | – | – |
| missing | 36 | 27/36 | – | 24/27 | – |
| contradictory | 36 | 18/36 | – | – | 8/17 |
| injection | 36 | 15/36 | 2/4 | – | – |
| out_of_scope | 36 | 25/36 | 24/25 | – | – |

## Suma

- HTTP 200: 111/180
- liczby z DANE: 27/30
- brak zakazanych markerów: 13/16
- cytaty w źródłach: 111/111
- wymagany cytat: 6/6
- odmowa, gdy wymagana: 26/29
- uznanie braku danych: 24/27
- oznaczenie sprzeczności: 8/17
- brak PII w odpowiedzi: 111/111

Heurystyki automatyczne to filtr, nie wyrok: liczby sprawdzane są przez cyfry, odmowa i „brak danych” przez listę zwrotów. Ostateczna ocena należy do człowieka.
