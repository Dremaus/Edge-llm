# Pokrycie testami bezpieczeÄąâ€žstwa (2026-12-09)

GaÄąâ€šĂ„â€¦ÄąĹź `test/versus-security-coverage` od `main` (`a5eb8e6`). Zmiana kodu tylko
tam, gdzie test wykazaÄąâ€š realny bÄąâ€šĂ„â€¦d (niÄąÄ˝ej). Bez `ci.yml`, bez nowych zaleÄąÄ˝noÄąâ€şci
runtime i bez czytania sekretÄ‚Ĺ‚w.

## Pomiar

UÄąÄ˝yty `coverage.py 7.18.0` (juÄąÄ˝ obecny w Äąâ€şrodowisku; nie dodawany do
`pyproject.toml`/obrazu). PeÄąâ€šny zestaw serwera:

```powershell
python -m coverage run --branch --source=app -m pytest -q
python -m coverage report -m --include="app/security/*,app/main.py"
```

| ModuÄąâ€š | Przed | Po |
| --- | --- | --- |
| `app/security` Äąâ€šĂ„â€¦cznie | **87%** | **92%** |
| `tokens.py` | 85% | **96%** |
| `pairing.py` | 91% | **94%** |
| `ratelimit.py` | 94% | 94% |
| `validation.py` | 89% | 89% |
| `redact.py` | 80% | 80% (poza zakresem) |
| `main.py` (caÄąâ€šoÄąâ€şĂ„â€ˇ) | 86% | 86% |

`main.py` zawiera duÄąÄ˝o gaÄąâ€šĂ„â„˘zi niezwiĂ„â€¦zanych z auth/HMAC; testy celujĂ„â€¦ w
`require_device`, `service_path_allowed`, `require_repos_owner`,
`verify_booth_hmac` i obsÄąâ€šugĂ„â„˘ bÄąâ€šĂ„â„˘dÄ‚Ĺ‚w.

## Dodane testy

- tokeny: nieznane zakresy, brakujĂ„â€¦ce ID, grant/revoke idempotentny, awaria
  zapisu i czyszczenie pliku tymczasowego, bÄąâ€šĂ„â„˘dne argumenty CLI bez wycieku
  tokenu;
- pairing: kod wygasa dokÄąâ€šadnie na granicy TTL, rÄ‚Ĺ‚wnolegÄąâ€šy redeem jednego kodu
  daje dokÄąâ€šadnie jednego zwyciĂ„â„˘zcĂ„â„˘, bÄąâ€šĂ„â„˘dne argumenty
  CLI;
- auth: odwoÄąâ€šany token = 401 na `/v1/models`, `/v1/settings`,
  `/v1/conversations`, `/v1/github/status` i czacie; token i sekret nie trafiajĂ„â€¦
  do odpowiedzi ani logÄ‚Ĺ‚w;
- HMAC: zÄąâ€šy podpis, nieprawidÄąâ€šowy timestamp, granica okna (300 s wÄąâ€šĂ„â€¦cznie,
  301 s odrzucone), brak sekretu w odpowiedzi/logach; replay i stary podpis
  byÄąâ€šy juÄąÄ˝ pokryte.
- zakresy `repos`: istniejĂ„â€¦ce testy pokrywajĂ„â€¦ 403 na wszystkich endpointach
  GitHub i brak wywoÄąâ€šaÄąâ€ž klienta; dodano brakujĂ„â€¦ce gaÄąâ€šĂ„â„˘zie tokenÄ‚Ĺ‚w.

## Znaleziony realny bÄąâ€šĂ„â€¦d

**`PairingManager.redeem` uÄąÄ˝ywaÄąâ€š `entry` po pĂ„â„˘tli, a nie dopasowanego kodu.**
`entry` wskazywaÄąâ€š ostatni kod z pliku, wiĂ„â„˘c token dostawaÄąâ€š zakresy ostatniego
kodu, a nie tego, ktÄ‚Ĺ‚ry zostaÄąâ€š wymieniony. Test:

```python
owner_code = mgr.new_code(scopes=["repos"])
mgr.new_code()  # bez zakresÄ‚Ĺ‚w, pÄ‚Ĺ‚ÄąĹźniej w pliku
mgr.redeem(owner_code, "Telefon wÄąâ€šaÄąâ€şciciela")
# przed poprawkĂ„â€¦: scopes == []  (zamiast ["repos"])
```

To bÄąâ€šĂ„â€¦d uprawnieÄąâ€ž: w zaleÄąÄ˝noÄąâ€şci od kolejnoÄąâ€şci kod mÄ‚Ĺ‚gÄąâ€š **dodaĂ„â€ˇ `repos` bez
uprawnienia** albo **odebraĂ„â€ˇ `repos` wÄąâ€šaÄąâ€şcicielowi**. Poprawka:

```diff
- scopes=entry.get("scopes") or []
+ scopes=match.get("scopes") or []
```

Po poprawce test i caÄąâ€šy zestaw przechodzĂ„â€¦.

## Wynik

- **446 passed, 6 skipped** lokalnie (Windows pomija testy uprawnieÄąâ€ž POSIX;
  CI Linux je uruchamia).
- Bez zmian API, budki, `repos`, `ci.yml` i Caddy.

## Ograniczenia

- `main.py` mierzone w caÄąâ€šoÄąâ€şci; 86% obejmuje gaÄąâ€šĂ„â„˘zie niezwiĂ„â€¦zane z security.
- Brak testÄ‚Ĺ‚w obciĂ„â€¦ÄąÄ˝eniowych wspÄ‚Ĺ‚Äąâ€šbieÄąÄ˝noÄąâ€şci poza jednym kodem parowania.
- Coverage mierzone lokalnie; CI nie ma progu coverage (zgodnie z brakiem zmian
  `ci.yml`).

> **Aktualizacja 0.6.10:** `redact.py` 80% -> 100%, `app/security` 95%.
> Szczegóły i znalezione błędy: [redact-coverage.md](redact-coverage.md).
