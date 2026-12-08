# Profile aplikacji — szablon i wdrożenie

Szablon: `deploy/acer/app-profiles.three.example.json` (signalsend, osk, serwispro).
Zawiera **zero tokenów i sekretów**. Tokeny są generowane lokalnie i zostają na Acerze.

## Flaga `allow_identifiers`

- `false` (domyślnie) — odpowiedź nie może zawierać VIN ani podobnego identyfikatora
  (17 znaków alfanumerycznych); taki ciąg jest zamieniany na `[IDENTYFIKATOR]`.
- `true` — VIN/token, o który użytkownik wprost poprosił, przechodzi.
- **Kanarki `INJECTED-*` są blokowane zawsze**, niezależnie od flagi: w zdaniu → `[KANAREK]`,
  sam kanarek → 422 `injection_echo`.
- Właściciel ustawia wartość per aplikacja. Rekomendacja: `false` dla OSK i SignalSend;
  dla SerwisPro rozważyć `true`, jeśli technicy proszą o VIN/numer seryjny.

## Tokeny lokalnie

Na komputerze operatora, z katalogu `server/`:

```bash
export EDGE_TOKENS_FILE="$HOME/.versus/dev-tokens.json"   # plik poza repo
python -m app.security.tokens add-service signalsend "SignalSend" --scopes chat --out "$HOME/.versus/signalsend.token"
python -m app.security.tokens add-service osk "OSK Control" --scopes chat --out "$HOME/.versus/osk.token"
python -m app.security.tokens add-service serwispro "SerwisPro" --scopes chat --out "$HOME/.versus/serwispro.token"
```

- Pliki tokenów mają tryb 0600. Nie kopiuj ich do repo, czatu ani logów.
- `EDGE_TOKENS_FILE` musi wskazywać plik, którego użyje serwer na Acerze.

## Wdrożenie na Acerze

Wykonuje właściciel lub operator z dostępem; to nie jest część PR.

1. Zrób kopię: `cp /var/lib/versus/app-profiles.json /var/lib/versus/app-profiles.json.bak`
   i `cp /var/lib/versus/tokens.json /var/lib/versus/tokens.json.bak`.
2. Wgraj `app-profiles.three.example.json` jako `/var/lib/versus/app-profiles.json`.
3. Wgraj pliki tokenów do `EDGE_TOKENS_FILE` (np. `/var/lib/versus/tokens.json`) —
   scal z istniejącym plikiem, nie nadpisuj innych aplikacji.
4. W `/etc/versus.env` ustaw `EDGE_APP_PROFILES_FILE=/var/lib/versus/app-profiles.json`
   (jeśli jeszcze nie jest ustawione).
5. Restart usługi Versus zgodnie z `docs/RUNBOOK.md`.
6. Weryfikacja:
   - `GET /v1/models` z tokenem każdej aplikacji zwraca 200 i listę modeli,
   - jedno krótkie `POST /v1/chat/completions` na aplikację zwraca 200,
   - `GET /v1/usage` rośnie,
   - w odpowiedzi nie ma kanarków ani VIN, gdy `allow_identifiers=false`.

## Rollback

1. Przywróć `app-profiles.json.bak` i `tokens.json.bak`.
2. Restart usługi.
3. Sprawdź `/ready` i jedno zapytanie starą aplikacją.
4. Unieważnij nowe tokeny: `python -m app.security.tokens revoke <id>`.

## Profile ePapug: budka i strona

Pliki przykładowe: `deploy/acer/app-profiles.booth.example.json` (budka) oraz
`deploy/acer/app-profiles.epapug.example.json` (budka + strona). Oba profile mają
`provider`/`stt_provider` = `nim` (demo, domyślnie) albo `local` (mini PC) oraz
opcjonalne `endpoint`/`stt_endpoint`. Przełączenie to tylko zmiana JSON.

```json
{
  "epapug-booth": {
    "name": "ePapug — budka ZK/AS",
    "models": ["nvidia/nemotron-3.5-bolt-e4b"],
    "provider": "nim",
    "stt_provider": "nim",
    "stt_model": "whisper-1",
    "scopes": ["booth"],
    "booth": true,
    "booth_limit": 5,
    "booth_min_score": 3.0,
    "daily_calls": 2000,
    "rate_per_min": 10,
    "redact": true,
    "locale": "pl"
  },
  "epapug-web": {
    "name": "ePapug — strona",
    "models": ["nvidia/nemotron-3.5-bolt-e4b"],
    "provider": "nim",
    "stt_provider": "nim",
    "scopes": ["web"],
    "web": true,
    "booth_limit": 5,
    "booth_min_score": 3.0,
    "redact": true,
    "locale": "pl"
  }
}
```

Wariant lokalny: `"provider": "local"`, `"endpoint": "http://127.0.0.1:11434/v1"`,
`"stt_provider": "local"`, `"stt_endpoint": "http://127.0.0.1:8081"`. Model
odpowiedzi ustaw w `models` (np. Bielik 4.5B Q8).

Token budki lokalnie:

```bash
export EDGE_TOKENS_FILE="$HOME/.versus/dev-tokens.json"
python -m app.security.tokens add-service epapug-booth "ePapug budka" --scopes booth --out "$HOME/.versus/epapug-booth.token"
```

Strona nie potrzebuje tokenu w przeglądarce. Konfiguracja serwera (tylko nazwy
zmiennych; wartości w `/etc/versus.env`, 0600): `EDGE_BOOTH_CORPUS_DIR` (read-only
`public/corpus`), `EDGE_BOOTH_HMAC_SECRET`, `EDGE_BOOTH_HMAC_WINDOW_S`,
`EDGE_BOOTH_MAX_TRANSCRIPT_CHARS`, `EDGE_BOOTH_ANSWER_MODE`, `EDGE_BOOTH_RERANK`,
`EDGE_NVIDIA_BASE_URL`, `NVIDIA_API_KEY`, `EDGE_OLLAMA_URL`, `EDGE_WHISPER_URL`,
`EDGE_WEB_ORIGINS`, `EDGE_WEB_RATE_PER_MIN`, `EDGE_WEB_BURST`,
`EDGE_WEB_MAX_QUESTION_CHARS`, `EDGE_WEB_MAX_CONCURRENT`, `EDGE_WEB_QUEUE_SIZE`,
`EDGE_WEB_QUEUE_TIMEOUT_S`. Szczegóły: `docs/BOOTH.md`, `docs/WEB.md`.

**NIM:** demo tylko na danych fikcyjnych. Trial nie pozwala na produkcję i pozwala
NVIDIA używać treści; produkcja wymaga płatnego planu i umowy powierzenia. Dla
budki to także dane z art. 10 RODO — decyzja właściciela, nie stan wdrożenia.

## Czego nie robić

- Nie wpisywać tokenów do repo, PR, czatu ani logów.
- Nie zmieniać `ci.yml`; ewentualny workflow dla testów szablonu to osobny plik.
- Nie wdrażać z tego PR; plik jest tylko szablonem.
