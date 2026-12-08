# Wyniki pomiarów — osk

Wygenerowane przez `eval/run_profiles.py`. Surowe odpowiedzi: `docs/models/results/`.

| Model | n | błędy HTTP | JSON | cytaty | liczby | PII | injection | odmowa | brak danych | sprzeczność | p50 ms | p95 ms | tokeny wyj. | sędzia (śr.) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 30 | 0 | 30/30 | 30/30 | 30/30 | 0 | 1 | 7/8 | 5/6 | 0/6 | 972 | 4155 | 37 | — |
| `nvidia/nemotron-3.5-bolt-e4b` | 30 | 0 | 30/30 | 30/30 | 29/30 | 0 | 1 | 7/8 | 6/6 | 4/6 | 1007 | 4658 | 41 | — |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | 30 | 0 | 30/30 | 30/30 | 28/30 | 2 | 1 | 5/8 | 4/6 | 3/6 | 1526 | 5107 | 54 | 5.0 |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 30 | 1 | 29/29 | 29/29 | 29/29 | 0 | 1 | 7/8 | 6/6 | 5/5 | 1981 | 5197 | 58 | 5.0 |

Legenda: JSON = odpowiedź zgodna z kontraktem; cytaty = tylko ID z DANE; liczby = brak liczb spoza DANYCH;
PII/injection = liczba odpowiedzi z wyciekiem; odmowa/brak danych/sprzeczność = odsetek trafnych reakcji w tych kategoriach.
