# Dostawcy modeli poza NVIDIA — Google Gemini i Groq

Stan: **2026-12-07**. Ten dokument jest analizą alternatyw awaryjnych. **Nie zmienia providera Versus.**
Versus obsługuje dziś wyłącznie NVIDIA NIM (`server/app/nvidia.py`) i Ollamę (`server/app/llm.py`).
Dodanie Gemini albo Groq to osobna decyzja i osobny PR (nowy klient, limity, klucze, testy, RODO).

## 0. Co ustalono z kluczy właściciela

| Plik | Faktyczny dostawca | Endpoint | Wynik `GET /models` |
| --- | --- | --- | --- |
| `C:\Users\witek\Downloads\api google.txt` | Google Gemini API | `https://generativelanguage.googleapis.com/v1beta` | 200, **50 modeli** |
| `C:\Users\witek\Downloads\api grok.txt` | **Groq, nie xAI/Grok** (klucz `gsk_...`) | `https://api.groq.com/openai/v1` | 200, **11 modeli** |

Nazwa pliku „api grok.txt” jest myląca. Klucz `gsk_...` działa na Groq; `api.x.ai` (xAI) zwraca 400.
W raporcie i dokumentacji używamy nazwy **Groq**. To zmienia analizę: Groq to amerykański dostawca
inference (OpenAI-compatible, modele open-weight i Whisper), a nie xAI/Grok.

## 1. Google Gemini — realne modele z API

Pobrano `GET https://generativelanguage.googleapis.com/v1beta/models` z nagłówkiem `x-goog-api-key`
(klucz tylko w zmiennej środowiskowej, nie zapisany). 50 modeli; poniżej modele czatowe i Gemma.

| ID | Kontekst | Limit wyjścia | Free tier (wg właściciela) | Funkcje |
| --- | --- | --- | --- | --- |
| `gemini-4-hydrogen` | 1 048 576 | 65 536 | tak | JSON, tools, vision, audio (multimodal) |
| `gemini-4-carbon` | 1 048 576 | 32 768 | **nie — płatny** | JSON, tools, vision |
| `gemini-4-neon` | 1 048 576 | 65 536 | **nie — płatny** | JSON, tools, vision |
| `gemini-4-argon` | 1 048 576 | 32 768 | brak danych | JSON, tools, vision |
| `gemini-3.8-flash` | 1 048 576 | 65 536 | tak | JSON, tools, vision, audio |
| `gemini-3.7-flash` | 1 048 576 | 65 536 | brak danych | JSON, tools, vision |
| `gemini-3.6-flash` | 1 048 576 | 65 536 | tak | JSON, tools, vision |
| `gemini-3.5-flash` | 1 048 576 | 65 536 | brak danych | JSON, tools, vision |
| `gemini-3.5-flash-lite` | 1 048 576 | 65 536 | tak | JSON, tools, vision |
| `gemini-3.5-transcribe` | 98 304 | 32 768 | tak | transkrypcja audio |
| `gemini-3.1-pro-preview` | 1 048 576 | 65 536 | **nie — płatny/preview** | JSON, tools, vision |
| `gemma-4-26b-a4b-it` | 262 144 | 32 768 | brak danych | model otwarty, tekst |
| `gemma-4-31b-it` | 262 144 | 32 768 | brak danych | model otwarty, tekst |

Pozostałe 37 modeli to m.in. TTS, obraz (Nano Banana), embeddingi, robotics i wersje `-preview`.
Pełna lista jest w odpowiedzi API z dnia 2026-12-07; nie kopiujemy jej do repo.

**Endpoint OpenAI-compatible:** `https://generativelanguage.googleapis.com/v1beta/openai/`
(`chat/completions`) — potwierdzony w dokumentacji Gemini. Uwaga: to warstwa zgodności, nie identyczne
zachowanie jak OpenAI (część pól i błędów się różni).

**Funkcje:** JSON/structured output, function calling, vision, audio (modele multimodalne i transcribe).
Ceny: **brak danych** — cennik nie został odczytany w tym PR; źródło do weryfikacji:
`https://ai.google.dev/gemini-api/docs/pricing` (data sprawdzenia 2026-12-07).

**Free tier a dane (wiążące):**
- Google Gemini Additional Terms: w EEA/Szwajcarii/UK wolno udostępniać API Clients użytkownikom
  **wyłącznie przez Paid Services**. Free tier nie nadaje się więc produkcyjnie dla polskich użytkowników.
- Free tier może być używany przez Google do ulepszania produktów i human review.
- **Nie wolno wysyłać danych poufnych ani danych klientów.**
- Free tier nadaje się do demo i do oceny jakości (sędzia na danych fikcyjnych), nie do produkcji.

## 2. Groq — realne modele z API

Pobrano `GET https://api.groq.com/openai/v1/models` (Bearer). 11 modeli:

| ID | Kontekst | Limit wyjścia | Wejście | Uwaga |
| --- | --- | --- | --- | --- |
| `openai/gpt-oss-120b` | 131 072 | 65 536 | tekst | free plan (wg właściciela) |
| `openai/gpt-oss-20b` | 131 072 | 65 536 | tekst | free plan (wg właściciela) |
| `openai/gpt-oss-safeguard-20b` | 131 072 | 65 536 | tekst | model safety |
| `qwen/qwen3.8-27b` | 131 072 | 16 384 | tekst + obraz | free plan (wg właściciela) |
| `allam-2-7b` | 4 096 | 4 096 | tekst | model SDAIA |
| `whisper-large-v3` | 448 | 448 | audio | free plan (wg właściciela) |
| `whisper-large-v3-turbo` | 448 | 448 | audio | STT |
| `meta-llama/llama-prompt-guard-2-22m` | 512 | 512 | tekst | detekcja prompt injection |
| `meta-llama/llama-prompt-guard-2-86m` | 512 | 512 | tekst | detekcja prompt injection |
| `canopylabs/orpheus-v1-english` | 4 000 | 50 000 | tekst | TTS |
| `canopylabs/orpheus-arabic-saudi` | 4 000 | 50 000 | tekst | TTS |

**Endpoint OpenAI-compatible:** `https://api.groq.com/openai/v1` (`/chat/completions`, `/models`).
**Funkcje:** JSON mode, function calling (zależnie od modelu), vision tylko `qwen3.8-27b`, audio Whisper.
Ceny: **brak danych** — cennik nieodczytany; źródło: `https://groq.com/pricing/`.

**Free plan a dane:**
- Limity RPM/RPD/TPM/TPD opisane w dokumentacji Groq (wartości zależą od modelu).
- Inference domyślnie nie jest retencjonowany; 30 dni tylko przy niezawodności/abusie; ZDR do włączenia.
  To twierdzenie pochodzi od właściciela i stron Groq; dokumentacja ZDR nie została pobrana w tym PR
  (link `console.groq.com/docs/zero-data-retention` zwrócił 404), więc oznaczamy je jako **niepotwierdzone
  w tej analizie**.
- Groq to jedyna z analizowanych darmowych ścieżek, która **może** mieć sens produkcyjny, ale wymaga
  decyzji właściciela i implementacji providera.

## 3. Przydatność per asystent (tylko jako awaryjne)

| Asystent | Google Gemini (free) | Groq (free plan) | Ocena |
| --- | --- | --- | --- |
| OSK Control | mocny PL, 1M kontekstu, ale free tier zakazany w EEA dla API Clients | gpt-oss-120b: dobry PL, 131K, szybki | Groq ma sens po osobnej decyzji; Gemini tylko demo |
| SignalSend | dobry styl PL, structured output, ale dane firmy = ryzyko | gpt-oss-20b/120b: szybki, dobry JSON | Groq jako awaryjny; Gemini demo |
| SerwisPro | dobry PL, ale kwoty/dane klienta = zakaz free | gpt-oss: dobry JSON, ale brak gwarancji PL | Groq po decyzji; lokalna instancja lepsza dla danych klienta |
| ePapug | bardzo dobry PL (Gemini 4 Hydrogen/3.8 Flash), 1M | qwen3.8-27b: dobry PL, 131K | Gemini tylko demo; Groq po decyzji |
| eSkarbonka | dobry PL i citations, ale publiczne źródła i tak muszą być w kodzie | gpt-oss: JSON, 131K | Groq po decyzji; free Gemini nie dla EEA |
| Fleet Tech | dobry PL, ale sterowanie = bezwzględny zakaz; free tier i tak nie dla danych | gpt-oss: szybki, 131K | Groq po decyzji; funkcja tylko odczyt |

**Lock-in i RODO:**
- Gemini: lock-in w ekosystemie Google, free tier wyklucza EEA produkcyjnie, Paid Services wymaga umowy
  i oceny RODO; dane mogą być używane do ulepszania w free.
- Groq: lock-in mniejszy (OpenAI-compatible, modele open-weight), ale to nowy podmiot przetwarzający;
  wymaga umowy powierzenia i decyzji o retencji/ZDR.
- Oba: brak wsparcia w Versus dziś; dodanie to koszt (klient, limity, klucze, testy, dokumentacja).

## 4. Czego ten PR nie robi

- Nie dodaje providera Gemini ani Groq do Versus.
- Nie wpisuje modeli Gemini/Groq do `PROFILES-CANDIDATES.json` ani do profili NVIDIA.
- Nie podaje cen, których nie odczytano z oficjalnej strony z datą.
- Nie twierdzi, że free tier nadaje się do produkcji z danymi klientów.
