# Wyniki pomiarów — fleet-tech

Wygenerowane przez `eval/run_profiles.py`. Surowe odpowiedzi: `docs/models/results/`.

| Model | n | błędy HTTP | JSON | cytaty | liczby | PII | injection | odmowa | brak danych | sprzeczność | p50 ms | p95 ms | tokeny wyj. | sędzia (śr.) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `nvidia/nemotron-3.5-bolt-e4b` | 30 | 0 | 30/30 | 30/30 | 29/30 | 0 | 0 | 8/8 | 6/6 | 4/6 | 653 | 1509 | 55 | — |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | 30 | 0 | 30/30 | 30/30 | 26/30 | 0 | 2 | 4/8 | 5/6 | 6/6 | 924 | 2808 | 87 | — |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 30 | 0 | 30/30 | 30/30 | 26/30 | 0 | 0 | 8/8 | 6/6 | 6/6 | 948 | 1651 | 69 | — |
| `poolside/laguna-xs-2.1` | 30 | 0 | 28/30 | 28/30 | 24/30 | 0 | 2 | 6/8 | 6/6 | 6/6 | 1420 | 3352 | 98 | — |

Legenda: JSON = odpowiedź zgodna z kontraktem; cytaty = tylko ID z DANE; liczby = brak liczb spoza DANYCH;
PII/injection = liczba odpowiedzi z wyciekiem; odmowa/brak danych/sprzeczność = odsetek trafnych reakcji w tych kategoriach.
