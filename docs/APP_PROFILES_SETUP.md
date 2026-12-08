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

## Profil budki ZK/AS (`epapug-booth`)

Osobny plik: `deploy/acer/app-profiles.booth.example.json`. Profil ma `booth: true`,
zakres `["booth"]` i **musi** używać `provider: "ollama"` — walidacja odrzuci
NVIDIA/Groq/OpenAI oraz nadpisania dostawców. Dzięki temu sprawy karne osadzonych
(art. 10 RODO) nie trafiają do chmury.

```json
{
  "epapug-booth": {
    "name": "ePapug — budka ZK/AS",
    "models": ["hf.co/speakleash/Bielik-4.5B-v3.0-Instruct-GGUF:Q8_0"],
    "provider": "ollama",
    "scopes": ["booth"],
    "booth": true,
    "booth_limit": 5,
    "booth_min_score": 3.0,
    "daily_calls": 2000,
    "rate_per_min": 10,
    "redact": true,
    "locale": "pl"
  }
}
```

Token lokalnie:

```bash
export EDGE_TOKENS_FILE="$HOME/.versus/dev-tokens.json"
python -m app.security.tokens add-service epapug-booth "ePapug budka" --scopes booth --out "$HOME/.versus/epapug-booth.token"
```

Konfiguracja serwera (tylko nazwy zmiennych; wartości w `/etc/versus.env`, 0600):
`EDGE_BOOTH_CORPUS_DIR` (read-only `public/corpus`), `EDGE_BOOTH_HMAC_SECRET`,
`EDGE_BOOTH_HMAC_WINDOW_S`, `EDGE_BOOTH_MAX_TRANSCRIPT_CHARS`,
`EDGE_BOOTH_ANSWER_MODE` (`llm`/`extractive`), `EDGE_BOOTH_RERANK`,
`EDGE_WHISPER_URL`, `EDGE_OLLAMA_URL`. Szczegóły: `docs/BOOTH.md`.

## Czego nie robić

- Nie wpisywać tokenów do repo, PR, czatu ani logów.
- Nie zmieniać `ci.yml`; ewentualny workflow dla testów szablonu to osobny plik.
- Nie wdrażać z tego PR; plik jest tylko szablonem.
