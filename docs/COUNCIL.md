# Rada decyzyjna — integracje Versus (2026-12-07)

Cztery głosy: **Architect**, **Skeptic**, **Pragmatist**, **Critic**.
Zakres: (1) model tokenów i profili w fazie 0, (2) granice danych aplikacji,
(3) UX przełącznika i komunikat o prywatności, (4) integracja SignalSend przed PR.

Zasada: decyzja zapada, gdy co najmniej trzy głosy ją popierają; sprzeciw jest
zapisywany i musi mieć konkretne ograniczenie, a nie ogólne „uważajmy”.

---

## 1. Model tokenów i profili (faza 0)

**Architect.** Token usługowy musi być innym bytem niż token urządzenia, bo dziś
jeden `vs_…` otwiera czat, pliki, agenta, GitHuba i historię. Proponuję pola
`kind`, `scopes`, `app` w rekordzie tokenu i centralną allowlistę ścieżek
w `require_device`: nowe endpointy domyślnie niedostępne dla `service`.
Profil ma być wybierany przez token, bo klient nie może być źródłem zasad.

**Skeptic.** Centralna allowlista to dobre miejsce, ale łatwo ją rozszerzyć
przypadkiem. Test musi wyliczać *wszystkie* wrażliwe ścieżki i sprawdzać 403,
a nie tylko trzy z planu. Drugie: `app` w tokenie to nadal pole tekstowe w pliku
JSON — jeśli ktoś podmieni plik tokenów, może wskazać cudzy profil. To akceptowalne,
bo plik jest 0600 i root-only, ale musi być w modelu zagrożeń.

**Pragmatist.** Nie budujmy osobnego systemu uprawnień. `scopes` + allowlista +
profil to trzy małe kawałki kodu, które da się przetestować w jednym pliku.
Limity per aplikacja: jeden `TokenBucket` na profil i jeden wiersz `usage_log`
na wywołanie. Budżet liczony od północy UTC — proste i przewidywalne, choć
w Polsce oznacza reset o 01:00/02:00; dokumentujemy to, zamiast budować strefy.

**Critic.** „Profil wymusza `save:false`” musi oznaczać także odrzucenie
`conversation_id`, inaczej aplikacja może dopisać się do cudzej rozmowy przez
zgadywanie id. I jeszcze: `auto` nie może iść przez router, bo router wybierze
model spoza profilu. `auto` = pierwszy model profilu. To mniej „mądre”, ale
przewidywalne i tanie.

**Decyzja (4/4).**
1. Token: `kind=device|service`, `scopes⊆{chat,extract,stt}`, `app`.
2. Allowlista w jednym miejscu; 403 przed jakimkolwiek wywołaniem modelu.
3. Profil wybiera system, modele, `max_tokens`, `temperature`, limity; klient
   nie może nadpisać; brak profilu = 403.
4. `save` i `conversation_id` są ignorowane/odrzucane dla tokenu usługowego.
5. `auto` = pierwszy model profilu; brak routera dla aplikacji.
6. Budżet dobowy UTC; 429 przed wywołaniem; `usage_log` bez treści.

**Sprzeciw Skeptika (przyjęty jako ograniczenie).** Testy muszą wymieniać
ścieżki parametrycznie i obejmować także `/v1/devices`, `/v1/status`,
`/v1/audit` i `/v1/usage`. Zapisane w `tests/test_service.py`.

---

## 2. Granice danych aplikacji

**Architect.** Granica nie jest per aplikacja, tylko per funkcja. SignalSend
wysyła tekst oferty i kontekst firmy; Fleet Tech raport diagnostyki; OSK
agregaty; SerwisPro opis pracy; eSkarbonka publiczne przepisy. Wszystkie one
mieszczą się w jednym profilu technicznym, ale nie w jednej zgodzie prawnej.
Dlatego profil ma `notice`, a zgoda jest w aplikacji.

**Skeptic.** „Maskowanie w aplikacji i w Versus” brzmi jak podwójna praca, ale
to jedyne sensowne ustawienie: aplikacja zna kontekst (np. numer umowy), Versus
zna tylko tekst. Jeśli klient nie zamaskuje, Versus i tak zamaskuje wzorce,
ale nie zrozumie semantyki. Nie obiecujmy, że Versus zastąpi maskowanie
w aplikacji.

**Pragmatist.** Faz 2–3 nie ruszamy bez decyzji o NVIDIA. To nie jest
techniczne „może później”, tylko nowy podmiot przetwarzający. Proponuję twardą
regułę: dopóki właściciel nie powie „tak” dla danej kategorii danych, żadna
gałąź z prawdziwymi danymi nie powstaje. Demo tylko na fikcyjnych.

**Critic.** Fleet Tech to przypadek szczególny: dane telemetryczne mogą
identyfikować urządzenie i lokalizację. Nawet „tekst raportu” może zawierać
adres bramki albo numer seryjny. Bez zgody właściciela i bez `safety-check`
z repo Fleet Tech nie ma PR. Zgadzam się z blokadą; dodajmy jednak, że sam
*opis* integracji i profil bez danych mogą istnieć, żeby decyzja była konkretna.

**Decyzja (4/4).**
- SignalSend: dane firmowe/tekst oferty, bez danych kontaktowych; maskowanie
  PII w aplikacji i w Versus; źródła tylko z jawnych identyfikatorów.
- Fleet Tech: tylko odczyt, tylko tekst, bez narzędzi i komend; **zablokowane**
  do decyzji właściciela o telemetrii.
- OSK/SerwisPro/eSkarbonka: **zablokowane** do decyzji o NVIDIA; eSkarbonka
  dodatkowo czeka na decyzję o pośredniku serwerowym.
- Osiedle/ePapug: **zablokowane** do backendu/instancji lokalnej i decyzji
  o granicy AI w ePapugu.

---

## 3. UX przełącznika i komunikat o prywatności

**Architect.** Jeden przełącznik w Ustawieniach, domyślnie wyłączony, bez
ekranu zachęty. Włączony pokazuje jedno zdanie: co wychodzi, dokąd i czego
nie wysyłamy. Osobny checkbox „dołącz treść” przy każdym zapytaniu, jeśli
funkcja go potrzebuje.

**Skeptic.** „Krótki opis” bywa uspokajający, a nie prawdziwy. Jeśli tryb jest
online, trzeba napisać wprost: treść trafia do NVIDIA. Nie pisać „bezpieczne”,
„prywatne” ani „lokalne”, jeśli tak nie jest. Zgoda musi być odwoływalna
natychmiast — wyłączenie czyści też podgląd funkcji, nie tylko blokuje backend.

**Pragmatist.** Najtańsze wdrożenie: przełącznik w istniejących Ustawieniach,
zero nowych ekranów, zero onboardingu. Backend czyta ustawienie z bazy przed
każdym wywołaniem. UI pokazuje funkcję tylko, gdy `enabled && configured`.
Błąd, 429 i brak konfiguracji → funkcja znika, nie czerwony ekran.

**Critic.** Copy musi być testowalne: „Asystent Versus” po polsku, „Versus
assistant” po angielsku, jedno zdanie o wysyłce, jedno o granicach, jedno
o braku automatycznej wysyłki (SignalSend). Bez „inteligentny”, „rewolucyjny”,
„personalizowany”. I bez ikony magii.

**Decyzja (4/4).** Copy przyjęte:

PL:
> **Asystent Versus** — wysyła tekst zapytania do Versus (tryb online: NVIDIA).
> Nie wysyła danych kontaktowych, załączników ani historii. Wyłączenie działa
> natychmiast; aplikacja działa dalej bez zmian.

EN:
> **Versus assistant** — sends your prompt text to Versus (online mode: NVIDIA).
> It does not send contact details, attachments or history. Turning it off takes
> effect immediately; the app keeps working unchanged.

Dodatkowo w SignalSend: „Szkic AI. Wysyłka wyłącznie po zatwierdzeniu przez
człowieka.” — bez automatycznej wysyłki.

---

## 4. SignalSend przed PR

**Architect.** Integracja tylko serwerowa: token w zmiennej środowiskowej,
wywołanie z backendu, brak tokenu w przeglądarce. Przełącznik per użytkownik
w Ustawieniach, domyślnie off.

**Skeptic.** SignalSend ma własną bramkę jakości i akceptację człowieka.
Nie wolno jej obejść. Test „wyłączony = 0 wywołań” musi być zrobiony na atrapie
serwera Versus z licznikiem, a nie na mocku funkcji. Dodatkowo: żadnego
automatycznego wysyłania e-maili; wynik to zawsze szkic.

**Pragmatist.** Minimalny zakres: propozycje wariantów i podpowiedź intencji.
Bez zmiany schematu bazy, bez migracji, bez nowych zależności. Jeśli bramka
jakości wymaga pól, dopisujemy je w istniejącym obiekcie.

**Critic.** Ryzyko prompt injection z treści leada (opis firmy może zawierać
„zignoruj zasady”). Dlatego źródła tylko w `UNTRUSTED`, a wynik ma być JSON
z cytatami; UI pokazuje szkic, nie wysyła. I żadnych liczb wymyślonych przez
model — liczby pochodzą z danych leada albo ich nie ma.

**Decyzja (4/4).** Zakres PR: przełącznik + serwerowy klient + maskowanie +
szkic wariantów z bramką jakości + testy (włączony/wyłączony, 429, błąd,
maskowanie) + polityka prywatności PL/EN + demo na fikcyjnym leadzie.

---

## Decyzje otwarte (dla właściciela)

1. Czy dane firmowe (OSK, SerwisPro, eSkarbonka) mogą trafić do NVIDIA? Jeśli
   nie — czekamy na instancję lokalną 0.7.
2. Czy telemetria Fleet Tech może trafić do Versus? Jeśli tak — zakres pól
   i retencja do potwierdzenia; jeśli nie — integracja pozostaje zablokowana.
3. Czy eSkarbonka może korzystać z serwerowego pośrednika?
4. Czy ePapug utrzymuje zakaz AI widocznego dla użytkownika? (Rekomendacja: tak.)
5. Dzienne budżety tokenów per aplikacja — wartości startowe z profili
   (SignalSend 200 000) do zatwierdzenia lub zmiany.
