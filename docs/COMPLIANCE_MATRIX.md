# Macierz zgodności integracji Versus

Data: 2026-12-07. Wymagania pochodzą z `docs/INTEGRACJE.md` §2–§6 i z decyzji
właściciela z 2026-12-07. Kolumna „Dowód” wskazuje plik lub test, nie deklarację.

| Wymaganie | Realizacja | Dowód | Stan |
| --- | --- | --- | --- |
| Jeden przełącznik w Ustawieniach | strona `/settings`, `settings.versus_enabled` | `src/ui.js`, `src/server.js` (SignalSend) | ✅ |
| Domyślnie wyłączony | brak wpisu = `0`; brak auto-włączania | `tests/versus.test.js` | ✅ |
| Krótki opis, co i dokąd | tekst PL przy przełączniku; sekcja PL/EN w polityce | `docs/COMPLIANCE.md` (SignalSend) | ✅ |
| Egzekwowanie na serwerze | `require_device` + `assertVersusEnabled`; wyłączony = 403 | `test_service_token_is_denied_outside_scope`, `wyłączony backend zwraca 403` | ✅ |
| Zero żądań do Versus przy wyłączeniu | test z atrapą i licznikiem | `wyłączony backend zwraca 403` (0 wywołań) | ✅ |
| Wyłączenie natychmiast, bez śladu | `save:false` wymuszone profilem; brak historii | `test_profile_overrides_client_system_and_forces_no_history` | ✅ |
| Aplikacja działa bez Versus | funkcja ukryta, brak twardej zależności | `tests/versus.test.js` (import bez Versus), UI bez przycisku | ✅ |
| Osobna zgoda na dane przy żądaniu | checkbox `include`; brak = 400 | `brak zgody na dołączenie treści` | ✅ |
| Dziennik zmiany przełącznika bez treści | `events.versus_toggle` | `ustawienie przełącznika...` | ✅ |
| Token tylko po stronie serwera | `VERSUS_TOKEN` w env, brak w UI | `src/config.js`, przegląd diffu | ✅ |
| Token usługowy z zakresem | `kind`, `scopes`, `app`; 403 poza zakresem | `app/security/tokens.py`, testy 403 | ✅ |
| Profil wybierany przez token | `device.app`; pola żądania ignorowane | `test_request_cannot_override_profile_or_app` | ✅ |
| Maskowanie PII w aplikacji | PESEL, NIP, REGON, IBAN, telefon, e-mail | `src/services/versus.js` (SignalSend) | ✅ |
| Maskowanie PII w Versus | druga warstwa w `redact.py` | `test_mask_pii_each_pattern`, `test_service_chat_masks_pii_before_model` | ✅ |
| Liczby i reguły liczy kod | brak modelu w kalkulatorach; model tylko szkic | `docs/INTEGRACJE.md` §3, SignalSend unslop | ✅ |
| Cytaty tylko z podanych źródeł | walidacja `sources` i odpowiedzi | `test_structured_response_rejects_unknown_citation` | ✅ |
| Fleet Tech tylko odczyt | brak narzędzi dla tokenów usługowych | allowlista ścieżek | ✅ (integracja ⛔) |
| SignalSend: akceptacja człowieka | szkic w formularzu, brak auto-wysyłki | `tests/versus.test.js` | ✅ |
| SignalSend: bramka jakości | `validateCopy` 90+ przed dodaniem wariantu | `wariant poniżej progu unslop` | ✅ |
| ePapug bez AI dla użytkownika | brak integracji | `docs/INTEGRACJE.md` §5 | ⛔ decyzja |
| Polityka prywatności PL/EN | sekcje w `COMPLIANCE.md` | SignalSend `docs/COMPLIANCE.md` | ✅ |
| Decyzje o danych firm i telemetrii | brak zgody = brak kodu z danymi | `docs/INTEGRACJE.md` §7, §9 | ⛔ właściciel |
| Budżety dzienne | profile `daily_tokens`; 429 | `test_daily_budget_returns_429_before_calling_model` | ✅ |
| Instancja lokalna dla PII | brak sprzętu | `docs/INTEGRACJE.md` 0.7 | ⛔ właściciel |

## Czego ta macierz nie dowodzi

- Nie dowodzi, że każdy format PII w wolnym tekście jest pokryty. Pokryte
  wzorce mają testy; nazwiska, adresy i numery umów nie są maskowane.
- Nie dowodzi, że logi i backupy Versus nie zawierają PII. W fazie 0 nie ma
  testu kanarka w logach i backupach; to pozycja do wykonania przed produkcją.
- Nie dowodzi zgodności prawnej. Polityka i podstawa prawna wymagają akceptacji
  właściciela lub prawnika.
