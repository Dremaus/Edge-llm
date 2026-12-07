# Audyt architektury integracji Versus

Data: 2026-12-07. Zakres: Versus (tokeny usługowe, profile, cytaty, dziennik)
oraz SignalSend (przełącznik, szkice, bramka unslop). Audyt wykonany przed PR,
na podstawie kodu i testów, nie na podstawie deklaracji.

## Warstwy

| # | Warstwa | Co sprawdzono | Wynik |
| --- | --- | --- | --- |
| 1 | Wejście HTTP | Rozmiar body, nagłówki bezpieczeństwa, brak `/docs` w produkcji | bez zmian, testy istniejące przechodzą |
| 2 | Tożsamość | `kind`, `scopes`, `app`; allowlista ścieżek | rozdzielone, testy 403 |
| 3 | Autoryzacja zasobów | pliki, agent, GitHub, historia, pamięć, ustawienia | 403 przed modelem |
| 4 | Profil aplikacji | system, modele, `max_tokens`, `temperature`, `save` | profil wygrywa z klientem |
| 5 | Limity | zapytania/min, budżet dzienny | 429 przed wywołaniem |
| 6 | Transformacja danych | maskowanie PII, źródła UNTRUSTED | dwie warstwy, testy wzorców |
| 7 | Wywołanie modelu | router tylko dla urządzeń, `auto` = pierwszy model profilu | brak routera dla aplikacji |
| 8 | Walidacja wyjścia | JSON, cytaty, puste odpowiedzi | 422 bez automatycznej naprawy |
| 9 | Zapis stanu | `save:false`, brak `conversation_id`, `usage_log` bez treści | testy |
| 10 | Transport | SSE dla urządzeń, JSON dla aplikacji, błędy w strumieniu | klienci mapują błędy |
| 11 | Klienci | timeout, 401/403/429/502/503, tryb disabled | testy Python i TypeScript |
| 12 | Dokumentacja | api, threat model, ADR, polityka PL/EN | kompletne dla fazy 0 i SignalSend |

## Znaleziska

| # | Znalezisko | Waga | Decyzja |
| --- | --- | --- | --- |
| A1 | Pierwotny plan nie izolował tokenów usługowych od historii i plików | wysoka | naprawione: allowlista i testy 403 |
| A2 | Klient mógł nadpisać prompt systemowy | wysoka | naprawione: profil zastępuje `system` |
| A3 | `auto` mogło wybrać model spoza profilu przez router | średnia | naprawione: pierwszy model profilu |
| A4 | Brak walidacji cytatów pozwalał dopisać źródło | wysoka | naprawione: `citations.py` i 422 |
| A5 | Dziennik mógłby ujawnić treść | średnia | naprawione: tabela bez kolumn treści |
| A6 | Kontrola budżetu nie jest atomowa przy równoległych żądaniach | średnia | otwarte, TODO(właściciel); opis w `THREAT_MODEL.md` H1 |
| A7 | Brak `request_id` w logach Versus i aplikacji | niska | otwarte, TODO(właściciel); korelacja ręczna |
| A8 | SignalSend nie ma ról użytkowników, więc dziennik przełącznika ma aktora `operator` | niska | zaakceptowane; produkt jest jednoosobowy |

## Wnioski

- Warstwy 1–5 i 7–11 nie mają znalezisk krytycznych po poprawkach.
- A6 i A7 nie blokują fazy 0; wymagają decyzji przed wzrostem ruchu.
- Każda nowa ścieżka w Versus musi wejść do allowlisty i testu 403, inaczej
  audyt traci ważność.
