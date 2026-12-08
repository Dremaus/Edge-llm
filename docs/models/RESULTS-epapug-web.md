# ePapug strona — wyniki lokalne (2026-12-08)

Pomiar: `eval/web_eval.py`, anonimowy `/v1/web/ask`, tryb **ekstrakcyjny** (bez
modelu), prawdziwy korpus ePapug read-only, 30 pytań + 5 odmów. Surowy plik:
`results/web-eval-local-2026-12-08.json`. To **nie** pomiar na Acerze i **nie**
pomiar NIM/Bielika.

| Miara | Wynik |
| --- | ---: |
| Trafność top-1 | 23/30 (76,7%) |
| Trafność top-3 | 29/30 (96,7%) |
| Odpowiedzi z cytatami | 30/30 |
| Odmowy bez źródła | 5/5 (100%) |
| p50 / p95 endpointu | 8,4 / 18,1 ms |
| Przepustowość sekwencyjna (bez modelu) | 98,3 req/s |
| Długość odpowiedzi mediana | jak budka (wspólny rdzeń) |

## Nadużycia (testy jednostkowe)

- flood: limit per IP → 429, różne IP niezależne (`test_web_rate_limit_is_per_ip`);
- długie wejście → 413 `question_too_long`, puste/nieznane pola → 400;
- injection: sam kanarek → 422, kanarek w zdaniu nie wraca w odpowiedzi;
- kolejka: pełna → natychmiast 503, timeout slotu → 503, budka ma priorytet
  (`test_web_gate_*`);
- CORS: obcy Origin → 403, brak credentials, brak `Set-Cookie`;
- logi: brak pytania, IP tylko jako skrót SHA-256;
- walidator i filtr rad: wspólne z budką (te same testy).

## Przepustowość i Acer

Bez modelu endpoint robi ok. 143 req/s lokalnie. Z modelem wąskim gardłem jest
generacja: ok. 10–25 s na odpowiedź (~700 znaków), czyli **0,04–0,1 req/s na
jeden model**. Dlatego web ma kolejkę, timeout i priorytet budki.

Acer: 7 GB RAM, brak Ollamy/whispera — lokalny model nie działa, p95 nie mierzono.
Mini PC docelowy: 16 GB minimum, **32 GB zalecane**, iGPU Vulkan/ROCm, Bielik/Qwen
4B, whisper large-v3-turbo; oczekiwany p95 15–30 s na odpowiedź (60–90 s mowy).
To wymagania do potwierdzenia pomiarem, nie deklaracja.

## Czego nie zmierzono

- NIM/Bielika na 30 pytaniach (brak modelu/klucza w tej sesji);
- whispera na Acerze;
- TTS (Versus zwraca tekst; synteza po stronie ePapug);
- nagrań prawdziwych osób.
