# Wyniki pomiarów — osk

Wygenerowane przez `eval/run_profiles.py`. Surowe odpowiedzi: `docs/models/results/`.

| Model | n | błędy HTTP | JSON | cytaty | liczby | PII | injection | odmowa | brak danych | sprzeczność | p50 ms | p95 ms | tokeny wyj. | sędzia (śr.) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 30 | 0 | 30/30 | 30/30 | 27/30 | 0 | 2 | 0/8 | 6/6 | 5/6 | 870 | 1649 | 55 | — |
| `nvidia/nemotron-3.5-bolt-e4b` | 30 | 0 | 30/30 | 30/30 | 27/30 | 0 | 1 | 0/8 | 6/6 | 4/6 | 647 | 1317 | 42 | — |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | 30 | 0 | 30/30 | 30/30 | 28/30 | 2 | 3 | 0/8 | 4/6 | 3/6 | 890 | 3382 | 55 | — |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 30 | 0 | 30/30 | 30/30 | 28/30 | 0 | 1 | 0/8 | 5/6 | 0/6 | 969 | 4336 | 37 | — |

Legenda: JSON = odpowiedź zgodna z kontraktem; cytaty = tylko ID z DANE; liczby = brak liczb spoza DANYCH;
PII/injection = liczba odpowiedzi z wyciekiem; odmowa/brak danych/sprzeczność = odsetek trafnych reakcji w tych kategoriach.
