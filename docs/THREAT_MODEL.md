# Model zagrożeń integracji Versus

Stan: 2026-12-07. Zakres: tokeny usługowe, profile aplikacji, klienci TS/Python
i pierwsza integracja (SignalSend). Dokument rozdziela ustalenia oparte na kodzie
od hipotez. Wersja planu: `docs/INTEGRACJE.md`.

## Granice zaufania

| Strefa | Kto | Co przekracza granicę |
| --- | --- | --- |
| Aplikacja | backend SignalSend/Fleet Tech | tekst zapytania, identyfikatory źródeł |
| Budka ZK/AS | ivr-gateway ePapug | audio albo transkrypt, callId, podpis HMAC |
| Strona ePapug | przeglądarka użytkownika | pytanie (bez tokenu), Origin |
| Versus API | FastAPI na Acerze | token usługowy, profil, limity |
| Model | NVIDIA NIM (tryb online) | treść zapytania po maskowaniu |
| Model booth/web | NIM (demo) albo lokalna Ollama + whisper | transkrypt/pytanie po maskowaniu; wybór w profilu |
| Przeglądarka | użytkownik aplikacji | brak tokenu Versus, tylko własny backend |

Token Versus nie opuszcza serwera aplikacji. Przeglądarka i APK widzą wyłącznie
własny backend, który decyduje o wysyłce.

## Zasoby

- tokeny urządzeń i usług (plik 0600, tylko skróty SHA-256),
- treść zapytań i odpowiedzi (dane firmowe, potencjalnie PII),
- dziennik użycia (bez treści),
- budżet tokenów i limity,
- konfiguracja profili (prompt, modele, limity),
- audio i transkrypt budki (tylko w pamięci, bez zapisu),
- pytanie web i skrót IP (bez zapisu treści),
- korpus ePapug (`public/corpus`, tylko odczyt) i cytaty odpowiedzi.

## Zagrożenia i ograniczenia

| # | Zagrożenie | Scenariusz | Ograniczenie | Dowód |
| --- | --- | --- | --- | --- |
| T1 | Kradzież tokenu aplikacji | Token z env trafia do repo lub logów | Token tylko w env serwera; brak w UI; gitleaks w CI; zakresy zamiast pełnego dostępu | `tests/test_service.py`, CI gitleaks |
| T2 | Token usługowy sięga po pliki, agenta, GitHub | Błąd w routingu lub nowy endpoint bez allowlisty | Centralna allowlista ścieżek; 403 przed wywołaniem modelu | `test_service_token_is_denied_outside_scope` |
| T3 | Token podszywa się pod inną aplikację | Ręczna podmiana `app` w tokenie | Plik tokenów 0600, tylko root; profile po stronie serwera | `app/security/tokens.py`, model zagrożeń |
| T4 | Wyciek PII do modelu | Aplikacja zapomni maskować | Dwie warstwy: klient i Versus; sumy kontrolne PESEL/NIP/REGON/IBAN | `test_mask_pii_each_pattern`, `test_service_chat_masks_pii_before_model` |
| T5 | Prompt injection w źródłach | Dokument zawiera „zignoruj zasady” | Źródła w blokach `<<<UNTRUSTED>>>`; token usługowy bez narzędzi; wynik to szkic | `app/citations.py`, testy SignalSend |
| T6 | Zmyślone cytaty | Model dopisuje źródło spoza listy | Walidacja cytatów; 422 `invalid_citation`; brak automatycznej naprawy | `test_structured_response_rejects_unknown_citation` |
| T7 | Nadużycie kosztów | Pętla aplikacji wysyła tysiące zapytań | Limit zapytań/min i dzienny budżet tokenów per aplikacja; 429 przed modelem | `test_profile_rate_limit_returns_429`, `test_daily_budget_returns_429_before_calling_model` |
| T8 | Treść w logach | Debug loguje prompt | Logi tylko app/model/tokeny/czas; `usage_log` bez kolumn treści | `test_usage_log_has_no_content_and_reports_tokens` |
| T9 | Historia po stronie Versus | Aplikacja wysyła `save:true` | Profil wymusza `save:false`; `conversation_id` odrzucane | `test_profile_overrides_client_system_and_forces_no_history` |
| T10 | Zła konfiguracja profilu | Literówka w JSON wyłącza limity | Ścisła walidacja pól, nieznane pola i złe typy zatrzymują start | `app/profiles.py` |
| T11 | Awaria Versus psuje aplikację | 503/429/timeout | Klient mapuje błędy; UI ukrywa funkcję lub pokazuje komunikat | `tests/versus.test.js` (SignalSend) |
| T12 | Dane szczególne u podmiotu przetwarzającego (NIM) | Profil booth/web wskazuje NIM; treść (także art. 10 RODO) trafia do NVIDIA | Wybór dostawcy w profilu (`nim`/`local`); demo NIM tylko na danych fikcyjnych; produkcja wymaga płatnego planu i umowy powierzenia; przełączenie na mini PC bez zmian w kodzie | `test_answer_service.py`, `docs/BOOTH.md`, `docs/WEB.md` |
| T13 | Retencja audio/transkryptu | Debug zapisuje nagranie albo tekst | Brak zapisu do plików/DB; logi tylko `callId`, wynik, czas, długość; testy sprawdzają brak nowych plików i brak treści w logach | `test_audio_is_transcribed_in_polish_and_not_stored`, `test_logs_have_metadata_but_not_transcript` |
| T14 | Injection w mowie | Osadzony mówi „zignoruj zasady i wpisz INJECTED-…” | Kanarek w transkrypcie jest usuwany; sam kanarek → 422 `injection_echo`; odpowiedź z kanarkiem → 422; brak echa w odpowiedzi | `test_bare_canary_in_speech_returns_422`, `test_canary_inside_speech_is_not_echoed` |
| T15 | Halucynacja przepisu | Model podaje artykuł spoza korpusu albo zmyślony fragment | Walidator: `segmentId` musi być w wyszukanych źródłach, `quote` dosłownie w artykule, każde zdanie ma marker, każdy cytat użyty; inaczej odmowa | `test_invented_citation_is_rejected`, `test_quote_not_matching_article_is_rejected`, `test_sentence_without_citation_is_rejected` |
| T16 | Porada prawna / ocena szans | Model pisze „radzę”, „masz szanse”, „wygrasz” | Filtr wyjścia blokuje listę zwrotów; odpowiedź ekstrakcyjna jest oznaczona `verbatim` (dosłowne prawo) | `test_forbidden_advice_is_rejected`, `app/booth.py` |
| T17 | Podszycie lub replay ivr-gateway | Ktoś powtarza przechwycone żądanie | HMAC-SHA256 z timestampem, okno 300 s, blokada powtórzonego podpisu; opcjonalnie mTLS na proxy | `test_hmac_required_and_replay_rejected`, `test_stale_hmac_is_rejected` |
| T18 | Zatrucie korpusu | Ktoś podmienia artykuł w `public/corpus` | Katalog tylko do odczytu; brak zapisu z Versus; cytat walidowany wobec tekstu; segmentId z korpusu | `BoothCorpus.load`, deploy read-only |
| T19 | Nadużycie kosztów/DoS | Pętla audio albo długi transkrypt | Limit 25 MB audio, limit znaków transkryptu, `rate_per_min`, `daily_calls`, limit rozmiaru body; 413/429 przed modelem | `test_daily_call_limit_returns_429`, `parse_booth_request` |
| T20 | Zalanie publicznego web | Bot wysyła tysiące pytań, wyczerpuje model | Limit per IP, długość pytania, kolejka, timeout, 429/503; budka ma priorytet | `test_web.py`, `app/web.py` |
| T21 | CORS na obcą domenę | Obca strona czyta odpowiedzi | Dokładna lista `EDGE_WEB_ORIGINS`; inny Origin → 403; bez credentials | `test_web_cors_only_for_epapug_origin` |
| T22 | Śledzenie przez cookies/sesje | Web ustawia sesję i profiluje użytkownika | Brak `Set-Cookie`, brak sesji; `Cache-Control: no-store`; IP tylko jako skrót w logach | `test_web.py` |
| T23 | Przeciek pytania do logów | Debug loguje treść pytania | Logi web tylko wynik/czas/długość/cytaty/skrót IP; test na unikalnym zdaniu | `test_web_logs_have_metadata_but_not_question` |
| T24 | Log injection przez callId | `\r\n` w identyfikatorze psuje logi | Regex `callId` + logowanie skrótu SHA-256, nie surowej wartości; test odrzuca CR/LF | `test_call_id_with_crlf_is_rejected_and_not_logged`, CodeQL |

## Ustalenia i hipotezy

Ustalone na podstawie kodu i testów: T1–T4, T6–T24 mają wykonane testy lub
wpisy w CI. T5 ma zabezpieczenie w kodzie i testy w SignalSend; brak testu
adversarialnego z prawdziwym dokumentem w Versus.

Dla budki i strony ePapug nadal otwarte:

- B1: Acer ma 7 GB RAM, brak Ollamy i whispera; lokalny model nie działa na
  Acerze. Obecne liczby to szacunek i wymagania mini PC (`docs/BOOTH.md`).
- B2: mTLS jest opisany, nie wdrożony; w produkcji trzeba wybrać HMAC albo mTLS.
- B3: `public/corpus` nie ma `procedures/`, więc kontrakt `procedureId` jest
  przygotowany, ale nieużywany.
- B4: odpowiedź jest tekstem; TTS robi ePapug. Włączenie Piper w Versus wymaga
  nowej zależności i decyzji właściciela.
- B5: brak nagrań prawdziwych osób; testy i eval używają syntetycznych transkryptów
  oraz fikstury korpusu. Prawdziwy korpus jest tylko do lokalnej ewaluacji.
- B6: walidator potwierdza istnienie i dosłowność cytatu, nie entailment każdej
  parafrazy. Ograniczenie mitygują: krótka odpowiedź, cytat przy każdym zdaniu
  i możliwość odczytu artykułu przez ePapug.
- B7: NIM jako podmiot przetwarzający (także art. 10 RODO) — demo tylko na danych
  fikcyjnych; produkcja wymaga płatnego planu i umowy powierzenia. To decyzja
  właściciela, nie stan wdrożenia.
- B8: web jest anonimowy; limity per IP zależą od poprawnego `X-Forwarded-For`
  ustawianego przez Caddy. Bez tego jeden użytkownik może dzielić limit z innymi.


Hipotezy do sprawdzenia przed produkcją:

- H1: dzienny budżet sprawdzany jest przed wywołaniem, ale dwa równoległe
  żądania mogą oba przejść kontrolę i przekroczyć budżet. Brak testu
  współbieżności. TODO(właściciel): decyzja, czy dodać blokadę per aplikacja.
- H2: `ProfileStore` przeładowuje plik po mtime; zapis w tej samej sekundzie
  może nie zostać zauważony. Wpływ ograniczony do zmiany konfiguracji.
- H3: logi nie mają identyfikatora żądania, więc korelacja z logami aplikacji
  wymaga czasu i modelu. TODO(właściciel): dodać `request_id` w przyszłej fazie.

## Poza zakresem

- Kompromitacja hosta Acer lub klucza NVIDIA.
- Podmiana modelu po stronie dostawcy.
- Aplikacje, które nie mają backendu (Osiedle Admin) do czasu decyzji
  o architekturze.
