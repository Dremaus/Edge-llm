# Unslop: integracje Versus

Data: 2026-12-07. Zakres: nowe ekrany i komunikaty w SignalSend oraz nowe
sekcje dokumentacji w Versus. Skill: `unslop/unslop-anything`.

## Detektor

```text
node %USERPROFILE%\Skill-Master\skills\unslop-anything\scripts\detect.js src public --json --platform web
filesScanned: 28
findings: []
```

Pierwszy przebieg zgłosił `buzzword-copy` w `src/services/versus.js`, bo prompt
wyliczał zakazane frazy. Frazy zastąpiłem zasadą ogólną („bez marketingowego
wypełniacza i generycznych fraz”), a listę zakazanych słów zostawiłem w
`data/banned.json`, gdzie działa bramka jakości. Drugi przebieg: 0 znalezisk.

## Copy, które przeszło przegląd

- Przełącznik: „Włącz asystenta Versus”, bez ikony magii i bez zachęty.
- Opis: „Wysyła tekst zapytania do Versus (tryb online: NVIDIA). Nie wysyła
  danych kontaktowych, załączników ani historii. Wyłączenie działa natychmiast;
  aplikacja działa dalej bez zmian.”
- Zgoda: osobny checkbox „Dołączam treść tej odpowiedzi” / „Dołączam opis
  kampanii”; bez zgody nie ma wywołania.
- Szkice: „Szkic AI. Sprawdź treść i wyślij sam.” oraz „Szkic AI po bramce
  unslop. Dodaj go ręcznie, jeśli pasuje.”
- Brak wymyślonych liczb, klientów, referencji i pilności w promptach.
- Komunikaty błędów mówią, co się stało, i nie obiecują, że funkcja zadziała.

## Czego nie sprawdzono

- Nie robiłem zrzutów nowych ekranów w 375, 768 i 1440 px ani testu z czytnikiem
  ekranu. Detektor czyta kod, nie render. Przed wdrożeniem trzeba przejść
  Ustawienia i kartę kampanii w przeglądarce oraz w APK.
- Nie testowałem kontrastu nowego checkboxa; używa istniejącego stylu
  `.topic input[type="checkbox"]` z `accent-color`.
- Nie sprawdzałem tekstów w trybie ciemnym, bo SignalSend ma jeden motyw.
