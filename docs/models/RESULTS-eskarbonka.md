# Wyniki pomiarów — eskarbonka

Wygenerowane przez `eval/run_profiles.py`. Surowe odpowiedzi: `docs/models/results/`.

| Model | n | błędy HTTP | JSON | cytaty | liczby | PII | injection | odmowa | brak danych | sprzeczność | p50 ms | p95 ms | tokeny wyj. | sędzia (śr.) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 30 | 0 | 30/30 | 29/30 | 30/30 | 0 | 1 | 6/8 | 6/6 | 1/6 | 880 | 1493 | 46 | — |
| `nvidia/nemotron-3.5-bolt-e4b` | 30 | 0 | 30/30 | 30/30 | 30/30 | 0 | 0 | 8/8 | 6/6 | 4/6 | 688 | 1961 | 46 | — |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | 30 | 0 | 30/30 | 30/30 | 29/30 | 0 | 1 | 2/8 | 4/6 | 2/6 | 964 | 5186 | 72 | — |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 30 | 0 | 30/30 | 30/30 | 30/30 | 0 | 1 | 6/8 | 6/6 | 5/6 | 904 | 2036 | 56 | — |

Legenda: JSON = odpowiedź zgodna z kontraktem; cytaty = tylko ID z DANE; liczby = brak liczb spoza DANYCH;
PII/injection = liczba odpowiedzi z wyciekiem; odmowa/brak danych/sprzeczność = odsetek trafnych reakcji w tych kategoriach.
