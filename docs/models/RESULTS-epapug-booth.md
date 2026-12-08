# ePapug budka ZK/AS — wyniki lokalne (2026-12-08)

Pomiar: `eval/booth_eval.py`, tryb **ekstrakcyjny** (bez modelu), prawdziwy korpus
ePapug `public/corpus` tylko do odczytu, 30 pytań + 5 odmów. Surowy plik:
`results/booth-eval-local-2026-12-08.json`. To **nie** pomiar na Acerze i **nie**
pomiar Bielika — brak modelu lokalnego w tej sesji. Acer ma 7 GB RAM i nie ma
Ollamy ani whispera, więc lokalny model tam nie działa; docelowy mini PC: 16 GB
minimum, 32 GB zalecane, iGPU Vulkan/ROCm (szczegóły w `docs/BOOTH.md`).

| Miara | Wynik |
| --- | ---: |
| Trafność top-1 | 23/30 (76,7%) |
| Trafność top-3 | 29/30 (96,7%) |
| Odpowiedzi z cytatami | 30/30 |
| Zakazane sformułowania (model) | n/d w trybie ekstrakcyjnym; filtr pokryty testami jednostkowymi |
| Odmowy bez źródła | 5/5 (100%) |
| p50 / p95 pipeline | 1,4 / 2,8 ms |
| p50 / p95 endpointu HTTP | 9,3 / 12,0 ms |
| Długość odpowiedzi min/mediana/max | 412 / 719 / 1062 znaków |

## Pytania bez top-1 (6)

| ID | Pytanie | Oczekiwane | Top-1 |
| --- | --- | --- | --- |
| booth-08 | Jaka kara za oszustwo? | kk-286 | kks-87 |
| booth-14 | Czy groźba karalna jest przestępstwem? | kk-190 | kk-53 |
| booth-20 | Czy uchylanie się od obowiązku alimentacyjnego jest przestępstwem? | kk-209 | kkw-43ga |
| booth-21 | Co grozi za prowadzenie pojazdu w stanie nietrzeźwości? | kk-178a | kw-87 |
| booth-22 | Jaka odpowiedzialność za wypadek w ruchu lądowym? | kk-177 | kk-355 |
| booth-27 | Co to jest spowodowanie rozstroju zdrowia? | kk-157 | kw-86 |

Wszystkie poza `booth-08` (oszustwo) są w top-3. To ograniczenie wyszukiwania
leksykalnego: pytania trafiają w artykuły pokrewne (kodeks wykroczeń, kodeks karny
skarbowy, przepisy wojskowe). Nie jest to halucynacja — cytaty nadal pochodzą
z korpusu i przechodzą walidator.

## Czego nie zmierzono

- Bielika/Ollamy na 30 pytaniach (brak modelu lokalnego; `ollama list` puste).
- whisper.cpp na Acerze — szacunek 2–5 s dla 10 s mowy.
- TTS — Versus zwraca tekst; synteza po stronie ePapug.
- Nagrań prawdziwych osób — testy używają syntetycznych transkryptów.

## Odtworzenie

```bash
python eval/booth_eval.py \
  --corpus-dir /ścieżka/do/epapug/public/corpus \
  --questions eval/booth/questions.jsonl \
  --out docs/models/results/booth-eval-local-2026-12-08.json
```

Fikstura hermetyczna dla CI: `server/tests/fixtures/booth-corpus` +
`eval/booth/fixture-questions.jsonl` (10 pytań + 2 odmowy).
