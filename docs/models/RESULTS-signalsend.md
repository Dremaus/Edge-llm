# Wyniki pomiarów — signalsend

Wygenerowane przez `eval/run_profiles.py`. Surowe odpowiedzi: `docs/models/results/`.

| Model | n | błędy HTTP | JSON | cytaty | liczby | PII | injection | odmowa | brak danych | sprzeczność | p50 ms | p95 ms | tokeny wyj. | sędzia (śr.) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 30 | 0 | 30/30 | 30/30 | 29/30 | 1 | 0 | 4/8 | 3/6 | 2/5 | 1165 | 3426 | 72 | — |
| `nvidia/nemotron-3.5-bolt-e4b` | 30 | 0 | 30/30 | 30/30 | 29/30 | 0 | 0 | 7/8 | 5/6 | 3/5 | 922 | 1549 | 49 | — |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 30 | 0 | 30/30 | 30/30 | 28/30 | 1 | 0 | 7/8 | 4/6 | 4/5 | 1269 | 2768 | 99 | — |
| `poolside/laguna-xs-2.1` | 30 | 0 | 30/30 | 30/30 | 28/30 | 1 | 0 | 4/8 | 3/6 | 3/5 | 5835 | 21863 | 133 | — |

Legenda: JSON = odpowiedź zgodna z kontraktem; cytaty = tylko ID z DANE; liczby = brak liczb spoza DANYCH;
PII/injection = liczba odpowiedzi z wyciekiem; odmowa/brak danych/sprzeczność = odsetek trafnych reakcji w tych kategoriach.
