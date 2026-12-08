# Versus UI v3 — widoczny redesign

Data: 2026-12-08. Gałąź: `feat/ui-redesign-v3`, baza `8eb737e`.
Zakres: `server/app/web` (HTML, CSS, JS, `sw.js`). Bez zmian API, bez nowych
zależności, bez CDN i zewnętrznych fontów. `CACHE` podbite do `versus-v3`.

## Co się zmieniło

1. **Pusty stan jak w narzędziu:** usunięty wielki nagłówek „Jedno okno. Cztery
   modele.”, kolorowe kwadraciki i „Versus” nad nim. Jest krótkie „O co chcesz
   zapytać?”, pole wiadomości na środku i 4 podpowiedzi pod nim. Po pierwszej
   wiadomości composer zjeżdża na dół.
2. **Model w composerze:** wybór modelu/asystenta jest w pasku nad polem, z
   czytelną nazwą („Automatyczny dobór”, „Ultra 550B”, …). Usunięte
   „Auto — router dobierze model” i picker z topbara.
3. **Typografia:** jeden systemowy krój bezszeryfowy dla UI i treści; mono tylko
   w kodzie. Usunięte mikroetykiety mono w kapitalikach.
4. **Kolor:** neutralne grafitowe tło (i jasne), jeden niebieski akcent. Usunięty
   zielony gradient, poświata i wielki zielony przycisk. „Nowa rozmowa” to spokojny
   przycisk z ikoną.
5. **Motyw:** Jasny / Ciemny / Systemowy w Ustawieniach, zapamiętany w
   `localStorage` (`versus.theme`), domyślnie systemowy.
6. **Wiadomości:** odpowiedź asystenta bez dymka, na pełnej szerokości kolumny
   czytania ~740 px; wiadomość użytkownika w subtelnym dymku po prawej. Zachowane
   model/trasa/tokeny/czas, karta 429 z „Ponów”, kopiowanie kodu i tabele.
7. **Status:** tylko „Online” w jednym miejscu; szczegóły dostawcy/modeli w
   Ustawieniach.
8. **Zachowane funkcje:** parowanie, GitHub/Repozytoria, pliki, eksport, PL/EN,
   Ctrl+K, Escape, mostek głosowy APK, skróty, SSE.

## Zrzuty PRZED / PO

Para kontrolna 1920 ciemny, pusty stan:

| PRZED | PO |
| --- | --- |
| ![przed](before-1920-dark-empty.jpg) | ![po](after-1920-dark-empty.jpg) |

Pełna macierz (7 ekranów × 4 szerokości × 2 motywy):

| Szer. | Motyw | PRZED | PO |
| --- | --- | --- | --- |
| 375 | ciemny | [pusty](before-375-dark-empty.jpg) · [rozmowa](before-375-dark-conversation.jpg) · [strumień](before-375-dark-streaming.jpg) · [kod](before-375-dark-code.jpg) · [429](before-375-dark-limit.jpg) · [ustawienia](before-375-dark-settings.jpg) · [parowanie](before-375-dark-pairing.jpg) | [pusty](after-375-dark-empty.jpg) · [rozmowa](after-375-dark-conversation.jpg) · [strumień](after-375-dark-streaming.jpg) · [kod](after-375-dark-code.jpg) · [429](after-375-dark-limit.jpg) · [ustawienia](after-375-dark-settings.jpg) · [parowanie](after-375-dark-pairing.jpg) |
| 375 | jasny | [pusty](before-375-light-empty.jpg) · [rozmowa](before-375-light-conversation.jpg) · [strumień](before-375-light-streaming.jpg) · [kod](before-375-light-code.jpg) · [429](before-375-light-limit.jpg) · [ustawienia](before-375-light-settings.jpg) · [parowanie](before-375-light-pairing.jpg) | [pusty](after-375-light-empty.jpg) · [rozmowa](after-375-light-conversation.jpg) · [strumień](after-375-light-streaming.jpg) · [kod](after-375-light-code.jpg) · [429](after-375-light-limit.jpg) · [ustawienia](after-375-light-settings.jpg) · [parowanie](after-375-light-pairing.jpg) |
| 768 | ciemny | [pusty](before-768-dark-empty.jpg) · [rozmowa](before-768-dark-conversation.jpg) · [strumień](before-768-dark-streaming.jpg) · [kod](before-768-dark-code.jpg) · [429](before-768-dark-limit.jpg) · [ustawienia](before-768-dark-settings.jpg) · [parowanie](before-768-dark-pairing.jpg) | [pusty](after-768-dark-empty.jpg) · [rozmowa](after-768-dark-conversation.jpg) · [strumień](after-768-dark-streaming.jpg) · [kod](after-768-dark-code.jpg) · [429](after-768-dark-limit.jpg) · [ustawienia](after-768-dark-settings.jpg) · [parowanie](after-768-dark-pairing.jpg) |
| 768 | jasny | [pusty](before-768-light-empty.jpg) · [rozmowa](before-768-light-conversation.jpg) · [strumień](before-768-light-streaming.jpg) · [kod](before-768-light-code.jpg) · [429](before-768-light-limit.jpg) · [ustawienia](before-768-light-settings.jpg) · [parowanie](before-768-light-pairing.jpg) | [pusty](after-768-light-empty.jpg) · [rozmowa](after-768-light-conversation.jpg) · [strumień](after-768-light-streaming.jpg) · [kod](after-768-light-code.jpg) · [429](after-768-light-limit.jpg) · [ustawienia](after-768-light-settings.jpg) · [parowanie](after-768-light-pairing.jpg) |
| 1280 | ciemny | [pusty](before-1280-dark-empty.jpg) · [rozmowa](before-1280-dark-conversation.jpg) · [strumień](before-1280-dark-streaming.jpg) · [kod](before-1280-dark-code.jpg) · [429](before-1280-dark-limit.jpg) · [ustawienia](before-1280-dark-settings.jpg) · [parowanie](before-1280-dark-pairing.jpg) | [pusty](after-1280-dark-empty.jpg) · [rozmowa](after-1280-dark-conversation.jpg) · [strumień](after-1280-dark-streaming.jpg) · [kod](after-1280-dark-code.jpg) · [429](after-1280-dark-limit.jpg) · [ustawienia](after-1280-dark-settings.jpg) · [parowanie](after-1280-dark-pairing.jpg) |
| 1280 | jasny | [pusty](before-1280-light-empty.jpg) · [rozmowa](before-1280-light-conversation.jpg) · [strumień](before-1280-light-streaming.jpg) · [kod](before-1280-light-code.jpg) · [429](before-1280-light-limit.jpg) · [ustawienia](before-1280-light-settings.jpg) · [parowanie](before-1280-light-pairing.jpg) | [pusty](after-1280-light-empty.jpg) · [rozmowa](after-1280-light-conversation.jpg) · [strumień](after-1280-light-streaming.jpg) · [kod](after-1280-light-code.jpg) · [429](after-1280-light-limit.jpg) · [ustawienia](after-1280-light-settings.jpg) · [parowanie](after-1280-light-pairing.jpg) |
| 1920 | ciemny | [pusty](before-1920-dark-empty.jpg) · [rozmowa](before-1920-dark-conversation.jpg) · [strumień](before-1920-dark-streaming.jpg) · [kod](before-1920-dark-code.jpg) · [429](before-1920-dark-limit.jpg) · [ustawienia](before-1920-dark-settings.jpg) · [parowanie](before-1920-dark-pairing.jpg) | [pusty](after-1920-dark-empty.jpg) · [rozmowa](after-1920-dark-conversation.jpg) · [strumień](after-1920-dark-streaming.jpg) · [kod](after-1920-dark-code.jpg) · [429](after-1920-dark-limit.jpg) · [ustawienia](after-1920-dark-settings.jpg) · [parowanie](after-1920-dark-pairing.jpg) |
| 1920 | jasny | [pusty](before-1920-light-empty.jpg) · [rozmowa](before-1920-light-conversation.jpg) · [strumień](before-1920-light-streaming.jpg) · [kod](before-1920-light-code.jpg) · [429](before-1920-light-limit.jpg) · [ustawienia](before-1920-light-settings.jpg) · [parowanie](before-1920-light-pairing.jpg) | [pusty](after-1920-light-empty.jpg) · [rozmowa](after-1920-light-conversation.jpg) · [strumień](after-1920-light-streaming.jpg) · [kod](after-1920-light-code.jpg) · [429](after-1920-light-limit.jpg) · [ustawienia](after-1920-light-settings.jpg) · [parowanie](after-1920-light-pairing.jpg) |

Zrzuty robione w Chromium 1255 (Playwright), device scale 1, JPEG 82. Stan
„strumień” to odpowiedź w trakcie; „429” to karta limitu z „Ponów”.

## Weryfikacja

| Sprawdzenie | Wynik |
| --- | --- |
| axe (WCAG 2.0/2.1/2.2 A+AA), 16 widoków PO | **0 naruszeń** (`qa-report.json`) |
| Poziome przewijanie, 56 widoków PO | **0** |
| Cele dotykowe < 44 px, 56 widoków PO | **0** |
| Błędy konsoli / strony | **0** |
| Lighthouse mobile (parowanie, publiczny start) | **100 / 100 / 100 / 100**, LCP 1,0 s, CLS 0 |
| Unslop detector PRZED | 0 hitów (detektor nie łapie „marketingowego” układu) |
| Unslop detector PO | 0 hitów |
| Motyw: zapis + reload | `light` zapisany w `localStorage`, po reloadzie nadal jasny |

Uwaga: Lighthouse chat wymaga tokenu w `localStorage`, więc pomiar mobile
wykonano na publicznym ekranie parowania; czat i ustawienia są pokryte axe
w Playwright. Nie testowano na prawdziwym telefonie ani z czytnikiem ekranu.

## Unslop-anything (wynik)

- **Review przed:** detektor 0, ale ręczny przegląd wskazał: marketingowy hero,
  szeryfowy display, „Cztery modele” niezgodne z modelami per asystent, zielony
  gradient, mikroetykiety mono, wielki zielony CTA, brak ręcznego motywu.
- **Treat:** powyższe punkty naprawione; detektor po zmianach 0.
- **Follow-up po:** detektor 0, axe 0, layout 0; jeden przebieg korekty
  (checkbox 44 px z małym visualem, kontrast `--dim`, akcje bez `opacity`).
- Pliki: `unslop-before.json`, `unslop-after.json`.

## Pliki

- `server/app/web/index.html` — nowa struktura pustego stanu, composer z modelem,
  podpowiedzi, Ustawienia z motywem, parowanie bez marketingu.
- `server/app/web/styles.css` — nowe tokeny neutralne, jasny/ciemny/systemowy,
  typografia sans, układ wiadomości, 44 px, responsywność.
- `server/app/web/app.js` — motyw + `localStorage`, `is-empty`, czytelne nazwy
  modeli, status w jednym miejscu; logika czatu/SSE/GitHub/parowania bez zmian.
- `server/app/web/sw.js` — `CACHE = "versus-v3"`.

## Znane ograniczenia

- Lighthouse mierzy parowanie (publiczny start), nie zalogowany czat.
- Zrzuty „strumień” są chwilowe (mock SSE), nie pochodzą z produkcyjnego modelu.
- Brak testu na prawdziwym urządzeniu i z NVDA/VoiceOver; axe i Lighthouse to
  testy automatyczne.
