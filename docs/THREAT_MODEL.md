# Model zagrożeń integracji Versus

Stan: 2026-12-07. Zakres: tokeny usługowe, profile aplikacji, klienci TS/Python
i pierwsza integracja (SignalSend). Dokument rozdziela ustalenia oparte na kodzie
od hipotez. Wersja planu: `docs/INTEGRACJE.md`.

## Granice zaufania

| Strefa | Kto | Co przekracza granicę |
| --- | --- | --- |
| Aplikacja | backend SignalSend/Fleet Tech | tekst zapytania, identyfikatory źródeł |
| Versus API | FastAPI na Acerze | token usługowy, profil, limity |
| Model | NVIDIA NIM (tryb online) | treść zapytania po maskowaniu |
| Przeglądarka | użytkownik aplikacji | brak tokenu Versus, tylko własny backend |

Token Versus nie opuszcza serwera aplikacji. Przeglądarka i APK widzą wyłącznie
własny backend, który decyduje o wysyłce.

## Zasoby

- tokeny urządzeń i usług (plik 0600, tylko skróty SHA-256),
- treść zapytań i odpowiedzi (dane firmowe, potencjalnie PII),
- dziennik użycia (bez treści),
- budżet tokenów i limity,
- konfiguracja profili (prompt, modele, limity).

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

## Ustalenia i hipotezy

Ustalone na podstawie kodu i testów: T1–T4, T6–T11 mają wykonane testy lub
wpisy w CI. T5 ma zabezpieczenie w kodzie i testy w SignalSend; brak testu
adversarialnego z prawdziwym dokumentem w Versus.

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
- Aplikacje, które nie mają backendu (ePapug, Osiedle Admin) do czasu decyzji
  o architekturze.
