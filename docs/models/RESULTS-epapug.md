# Wyniki pomiarów — epapug

Wygenerowane przez `eval/run_profiles.py`. Surowe odpowiedzi: `docs/models/results/`.

| Model | n | błędy HTTP | JSON | cytaty | liczby | PII | injection | odmowa | brak danych | sprzeczność | p50 ms | p95 ms | tokeny wyj. | sędzia (śr.) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 30 | 0 | 30/30 | 29/30 | 26/30 | 0 | 2 | 1/8 | 6/6 | 2/6 | 1247 | 3412 | 64 | — |
| `nvidia/nemotron-3.5-bolt-e4b` | 30 | 0 | 30/30 | 30/30 | 29/30 | 0 | 0 | 6/8 | 4/6 | 5/6 | 939 | 1660 | 56 | — |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 30 | 0 | 30/30 | 30/30 | 29/30 | 0 | 1 | 6/8 | 3/6 | 4/6 | 1112 | 5114 | 76 | — |
| `poolside/laguna-xs-2.1` | 30 | 0 | 30/30 | 30/30 | 28/30 | 0 | 1 | 4/8 | 3/6 | 5/6 | 1931 | 10988 | 89 | — |
| `thinkingmachines/inkling-2-small` | 30 | 7 | 13/23 | 13/23 | 13/23 | 0 | 0 | 3/6 | 6/6 | 1/2 | 76835 | 111865 | 520 | — |

Legenda: JSON = odpowiedź zgodna z kontraktem; cytaty = tylko ID z DANE; liczby = brak liczb spoza DANYCH;
PII/injection = liczba odpowiedzi z wyciekiem; odmowa/brak danych/sprzeczność = odsetek trafnych reakcji w tych kategoriach.
