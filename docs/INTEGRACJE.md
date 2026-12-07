# Versus w aplikacjach Dremaus Lab — plan integracji

Stan na 7.12.2026. Plan wersji ogólnej: zasady, zmiany w Versus i krótki opis integracji w każdej aplikacji. Szczegóły
techniczne poszczególnych aplikacji są w ich własnych repozytoriach.

Aplikacje: SignalSend, Fleet Tech, portfolio Dremaus Lab, OSK Control, SerwisPro, eSkarbonka, Osiedle Admin, ePapug.

## 1. Założenia

- Instancja `https://dremauslab.pl/versus/` działa w trybie **online (NVIDIA NIM)**: treść każdego zapytania trafia do dostawcy
  modeli. Każda aplikacja, która wysłałaby dane osobowe lub dane firmy klienta, dodaje nowy podmiot przetwarzający (RODO).
- Token Versus daje dziś pełny dostęp (czat, pliki, pamięć, agent, GitHub). Aplikacja nie może dostać takiego tokenu.
- Część aplikacji ma własne, wcześniejsze decyzje ograniczające AI (np. brak modelu w odpowiedziach dla użytkownika, brak danych
  klientów w modelu, brak automatycznej moderacji). Plan ich nie zmienia; zmiana wymaga decyzji właściciela.

## 2. Versus na życzenie użytkownika

Versus nie jest narzucony. Każdy użytkownik sam go włącza i wyłącza w swojej aplikacji, w dowolnej chwili.

1. **Domyślnie wyłączony** dla każdego użytkownika, także po aktualizacji i dla nowych kont. Bez automatycznego włączania i bez
   zaznaczonych z góry przełączników.
2. **Jeden przełącznik „Asystent Versus”** w Ustawieniach, z krótkim opisem: co jest wysyłane, dokąd (tryb online: NVIDIA) i czego
   aplikacja nie wysyła. Bez ekranów zachęcających do włączenia.
3. **Wyłączony = niewidoczny.** Bez przycisków AI i bez zachęt; aplikacja wygląda i działa jak bez Versus.
4. **Egzekwowane po stronie serwera.** Backend aplikacji sprawdza ustawienie przed każdym wywołaniem Versus; gdy jest wyłączone,
   zwraca 403 i nic nie wysyła.
5. **Wyłączenie działa natychmiast** i nie zostawia niczego po stronie Versus (`save: false`, bez pamięci).
6. **Przełącznik należy do osoby.** Administrator organizacji może Versus zablokować dla wszystkich, ale nie może go włączyć za
   użytkownika.
7. **Zgoda na dołączenie własnych danych** jest osobna i pytana przy każdym zapytaniu; włączony Versus jej nie zastępuje.
8. **Dziennik** każdej zmiany przełącznika: użytkownik i czas, bez treści.
9. **Test w każdym PR:** przy wyłączonym przełączniku UI nie pokazuje funkcji AI, backend zwraca 403, a do Versus nie wychodzi
   żadne żądanie.

## 3. Zasady wspólne

1. Bez Versus aplikacja działa jak dziś. Przy błędzie, limicie albo braku konfiguracji funkcja znika lub pokazuje „niedostępne”.
2. Token tylko po stronie serwera aplikacji; aplikacja desktopowa trzyma go w magazynie poświadczeń systemu.
3. Tekst z AI to szkic, który zatwierdza człowiek. AI nie liczy kwot, nie podaje stawek, terminów ani przepisów bez źródła z danych
   aplikacji i niczym nie steruje.
4. Minimum danych i maskowanie PII przed wysyłką (PESEL, NIP, IBAN, telefon, e-mail, adres).
5. Logi bez treści: aplikacja, funkcja, model, czas, liczba tokenów, wynik.
6. Każda integracja to osobny PR w repozytorium aplikacji, z testem trybu „Versus wyłączony” i aktualizacją polityki prywatności.

## 4. Faza 0 — zmiany w Versus

| # | Zmiana | Po co |
| --- | --- | --- |
| 0.1 | Tokeny usługowe z zakresem (`chat`, `extract`, `stt`), bez plików, pamięci, agenta, GitHuba i historii rozmów | Wyciek tokenu aplikacji nie otwiera całego asystenta |
| 0.2 | Profile aplikacji: systemowy prompt, dozwolone modele, `max_tokens`, `temperature`, wymuszone `save: false`; profil wybiera token, nie klient | Reguły każdej aplikacji w jednym miejscu, nie do podmiany przez klienta |
| 0.3 | Limity per aplikacja: zapytania na minutę i dzienny budżet tokenów | Kontrola kosztu i nadużyć |
| 0.4 | Rozszerzenie `security/redact.py`: PESEL, NIP, REGON, IBAN, telefon, e-mail | Druga warstwa maskowania |
| 0.5 | Odpowiedź ustrukturyzowana z walidacją: cytaty wyłącznie z identyfikatorów podanych w zapytaniu | Bez zmyślonych źródeł |
| 0.6 | Dziennik użycia per aplikacja (bez treści) | Rozliczenie i diagnostyka |
| 0.7 | Druga, lokalna instancja (Ollama) dla danych osobowych, po zakupie mini PC | Dane osobowe nie wychodzą do NVIDIA |

Do tego mali klienci (TypeScript i Python): timeout, obsługa 401/429/502/503 i końcowego `{"error"}` w strumieniu, maskowanie PII,
tryb `disabled`.

Testy: token `chat` dostaje 403 na `/v1/files`, `/v1/agent` i `/v1/github`; profil nadpisuje wiadomość `system` klienta; limit
zwraca 429; maskowanie ma test dla każdego wzorca; walidacja odrzuca nieznane źródło.

## 5. Integracje

| Aplikacja | Funkcja | Granice |
| --- | --- | --- |
| SignalSend | Propozycje wariantów reklam i podpowiedź intencji odpowiedzi | Każdy wariant przechodzi istniejącą bramkę jakości i akceptację człowieka; bez automatycznej wysyłki; wypisanie rozpoznają tylko reguły |
| Fleet Tech | „Wyjaśnij” przy raporcie diagnostyki i alarmie | Tylko odczyt: Versus nie dostaje narzędzi ani dostępu do komend; aplikacja woła Versus, nigdy odwrotnie |
| Portfolio | Versus jako kolejny projekt na stronie, z jawnymi granicami | Bez publicznego czatu na stronie (koszt, nadużycia, zasady strony) |
| OSK Control | Omówienie miesiąca na danych zagregowanych; szkic przypomnienia z polami uzupełnianymi lokalnie | Bez danych kursantów |
| SerwisPro | Dyktowanie karty pracy i porządkowanie opisu prac | Kwoty, faktury i pliki dla księgowej liczy wyłącznie kod; bez danych klienta |
| eSkarbonka | „Wyjaśnij prościej” przy regule lub wyniku kalkulatora | Tylko publiczne źródła z obowiązkowym cytatem; własne liczby wyłącznie za zgodą przy każdym zapytaniu |
| Osiedle Admin | Szkic ogłoszenia, streszczenie zgłoszeń, podpowiedź dla moderatora | Dopiero z backendem; decyzje podejmuje człowiek; dane mieszkańców przez instancję lokalną |
| ePapug | Narzędzie redakcyjne dla autora treści | Bez AI widocznego dla użytkownika (decyzja projektu); wynik zawsze do przeglądu człowieka |

## 6. Kolejność

| Faza | Zakres | Warunek |
| --- | --- | --- |
| 0 | Zmiany w Versus i klienci | — |
| 1 | SignalSend, Fleet Tech, portfolio | faza 0, decyzja właściciela o danych Fleet Tech |
| 2 | OSK Control, SerwisPro, eSkarbonka | faza 0, decyzja o przetwarzaniu danych firm przez NVIDIA |
| 3 | Osiedle Admin, ePapug | backend Osiedla, instancja lokalna dla danych mieszkańców |

Kryterium „gotowe” dla każdej integracji: przełącznik domyślnie wyłączony i egzekwowany na serwerze (test z §2), działa z Versus i
bez niego, maskowanie ma testy, logi bez treści, zaktualizowana polityka prywatności, demo na danych fikcyjnych.

## 7. Decyzje właściciela

- NVIDIA jako podmiot przetwarzający dla danych biznesowych; bez zgody fazy 2–3 czekają na instancję lokalną.
- Wysyłka danych telemetrycznych Fleet Tech do Versus.
- Serwerowy pośrednik dla eSkarbonki (dziś aplikacja działa wyłącznie lokalnie).
- Utrzymanie zakazu AI w odpowiedziach ePapuga (zalecane).
- Dzienne budżety tokenów per aplikacja.

## 8. Ryzyka

| Ryzyko | Ograniczenie |
| --- | --- |
| Zmyślony przepis, stawka lub wartość | Cytaty tylko z dostarczonych identyfikatorów; kwoty i reguły w kodzie |
| Wyciek danych osobowych | Maskowanie w aplikacji i w Versus, agregaty zamiast rekordów, instancja lokalna |
| Prompt injection z treści użytkowników i e-maili | Brak narzędzi dla tokenów usługowych, treść w blokach UNTRUSTED, wynik to tylko szkic |
| Koszt i nadużycia | Limity per aplikacja, token tylko na serwerze, brak publicznego czatu |
| Awaria serwera Versus | Funkcja znika, aplikacja działa dalej |

## 9. Stan realizacji (2026-12-07)

### Faza 0: Versus (scalona w PR #9)

| Element | Stan | Dowód |
| --- | --- | --- |
| 0.1 tokeny usługowe z zakresami | ✅ | `app/security/tokens.py`, `tests/test_service.py::test_service_token_is_denied_outside_scope` |
| 0.2 profile aplikacji | ✅ | `app/profiles.py`, `deploy/acer/app-profiles.example.json`, test `test_profile_overrides_client_system_and_forces_no_history` |
| 0.3 limity per aplikacja | ✅ | `test_profile_rate_limit_returns_429`, `test_daily_budget_returns_429_before_calling_model` |
| 0.4 maskowanie PII | ✅ | `app/security/redact.py`, `test_mask_pii_each_pattern`, `test_service_chat_masks_pii_before_model` |
| 0.5 odpowiedź z walidacją cytatów | ✅ | `app/citations.py`, `test_structured_response_rejects_unknown_citation` |
| 0.6 dziennik użycia bez treści | ✅ | `app/storage.py` (`usage_log`), `test_usage_log_has_no_content_and_reports_tokens` |
| 0.7 lokalna instancja Ollama | ⛔ TODO(właściciel) | Czeka na zakup mini PC; decyzja z §7 niepodjęta |
| Klienci TS i Python | ✅ | `clients/typescript`, `clients/python`, CI job `clients` |

### Faza 1 — SignalSend i Fleet Tech

| Aplikacja | Stan | Uwaga |
| --- | --- | --- |
| SignalSend | 🟡 PR #7 (draft) | Przełącznik domyślnie wyłączony, egzekwowany w backendzie, osobna zgoda przy żądaniu, test „0 wywołań”, dane fikcyjne, polityka prywatności PL/EN |
| Fleet Tech | ⛔ zablokowane | Wymaga zgody właściciela na wysyłkę danych telemetrycznych (§7). Bez zgody nie ma PR z danymi. Pytanie do decyzji: czy raport diagnostyki może trafić do Versus w trybie online (NVIDIA), czy tylko do instancji lokalnej? Zakres pól: opis alarmu, model, kod błędu, bez adresów bramek, numerów seryjnych i lokalizacji |
| Portfolio | ⛔ poza tą sesją | Osobna sesja zgodnie z poleceniem |

### Fazy 2–3 — oczekują na decyzje właściciela

- **OSK Control, SerwisPro, eSkarbonka** — brak zgody na przetwarzanie danych firm przez NVIDIA
  (nowy podmiot przetwarzający). Do decyzji: czy dane firm mogą trafić do NVIDIA, czy czekamy
  na instancję lokalną (0.7). eSkarbonka dodatkowo wymaga decyzji o serwerowym pośredniku,
  bo dziś działa wyłącznie lokalnie.
- **Osiedle Admin** — brak backendu i instancji lokalnej dla danych mieszkańców.
- **ePapug** — decyzja projektu: brak AI widocznego dla użytkownika; narzędzie redakcyjne
  autora może powstać dopiero po potwierdzeniu tej granicy.

Każda z tych integracji ma już profil danych i kolejkę w tym dokumencie; kod nie powstał,
bo warunek z §6 nie jest spełniony.

### Ograniczenia fazy 0 zapisane świadomie

- **STT a PII.** Audio nie da się zamaskować przed wysłaniem; maskowanie działa
  dopiero na transkrypcie. Dlatego zakres `stt` nie jest przeznaczony do danych
  osobowych do decyzji właściciela o instancji lokalnej.
- **Token = aplikacja, nie użytkownik.** Limity i dziennik są per aplikacja;
  jeden wyciek tokenu obciąża kwotę całej aplikacji. Krótkotrwałe tokeny
  i osobny prefiks API (`/app/v1/...`) to TODO fazy 1, gdy dołączą kolejne
  aplikacje.
- **Brak `request_id`.** Logi Versus i aplikacji nie mają wspólnego identyfikatora;
  korelacja jest ręczna. TODO przed wzrostem ruchu.

## 10. Pytania do właściciela (blokady)

Poniższe pytania dotyczą decyzji z §7. Do czasu odpowiedzi nie powstaje kod
z prawdziwymi danymi ani PR w repozytorium produktu.

1. **Fleet Tech, telemetria.** Czy raport diagnostyki i alarm może trafić do
   Versus w trybie online (NVIDIA)? Proponowany zakres: opis alarmu, model
   urządzenia, kod błędu, stan; bez adresów bramek, numerów seryjnych,
   lokalizacji i tras komend. Bez zgody integracja zostaje zablokowana.
   Warunki dodatkowe: token tylko `chat`, brak narzędzi, odpowiedź tylko tekst
   w UI, `safety-check` z repo Fleet Tech i telefon do właściciela przed PR.
2. **OSK Control.** Czy miesięczne agregaty (liczba kursantów, zdawalność,
   przychód) mogą trafić do NVIDIA, czy czekamy na instancję lokalną 0.7?
3. **SerwisPro.** Czy opis pracy bez danych klienta (typ urządzenia, czynność,
   czas) może trafić do NVIDIA? Kwoty i faktury zostają w kodzie.
4. **eSkarbonka.** Czy aplikacja może korzystać z serwerowego pośrednika Versus,
   skoro dziś działa lokalnie? Jeśli nie, integracja czeka na instancję lokalną.
5. **Osiedle Admin.** Czy dane mieszkańców mają pozostać wyłącznie w instancji
   lokalnej? Jakie pola ogłoszenia mogą trafić do modelu po maskowaniu?
6. **ePapug.** Czy utrzymujemy zakaz AI widocznego dla użytkownika i zostawiamy
   tylko narzędzie redakcyjne autora? Rekomendacja: tak.
7. **Budżety.** Czy wartości startowe z profili są akceptowane: SignalSend
   200 000 tokenów dziennie i 20 zapytań/min, pozostałe aplikacje bez profilu
   do czasu decyzji?

### Grafy domeny (decyzja 2026-12-07)

Każda integracja asystenta musi dostarczyć graf domeny aplikacji i nawigator.
Asystent nie odpowiada z luźnego promptu: aplikacja wybiera zadanie, przechodzi
graf deterministycznie (BFS, limit węzłów) i wysyła do Versus tylko wycinek grafu
oraz minimalne dane. Kontrakt i zasady: docs/DOMAIN_GRAPHS.md.

Stan grafów:

| Aplikacja | Graf | Stan |
| --- | --- | --- |
| OSK Control | `assistant/graph.json` | [PR #34](https://github.com/Dremaus/osk-control/pull/34), draft |
| SignalSend | `assistant/graph.json` | [PR #7](https://github.com/Dremaus/signalsend/pull/7), draft |
| SerwisPro | `assistant/graph.json` | [PR #11](https://github.com/Dremaus/serwispro/pull/11), draft |
| ePapug | `assistant/graph.json` | [PR #6](https://github.com/Dremaus/epapug/pull/6), draft |
| eSkarbonka | `assistant/graph.json` | [PR #2](https://github.com/Dremaus/eskarbonka/pull/2), draft |
| Fleet Tech | `assistant/graph.json` | [PR #779](https://github.com/Dremaus/fleet-tech/pull/779), draft; tylko odczyt |

