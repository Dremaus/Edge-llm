# Weryfikacja integracji Versus (2026-12-07)

Każdy wynik pochodzi z uruchomionego polecenia w tej sesji. Nie ma tu ocen
ani deklaracji bez dowodu.

## Versus

```text
cd server
.venv\Scripts\python -m pytest -q
270 passed, 4 skipped
```

```text
.venv\Scripts\python -m pytest -q ..\clients\python\tests
10 passed
```

```text
cd ..\clients\typescript
npm test
9 passed
```

Zakres nowych testów: `tests/test_service.py` (26 testów), maskowanie PII
w `tests/test_security.py`, klienci w `clients/`.

## SignalSend

```text
node --test tests/*.test.js
tests 94, pass 94, fail 0
```

Testy integracji (`tests/versus.test.js`, 9):

- wyłączony: UI bez przycisku, 0 wywołań atrapy Versus,
- wyłączony: backend 403, 0 wywołań,
- brak zgody: 400, 0 wywołań,
- włączony: szkic w polu, `save:false`, brak `outbound_replies`,
- maskowanie PII w payloadzie,
- wariant po bramce unslop, ręczne dodanie,
- wariant poniżej progu: 422, bez zapisu,
- przełącznik i zdarzenie bez treści,
- 429: strona z komunikatem, brak wysyłki.

```text
node %USERPROFILE%\Skill-Master\skills\unslop-anything\scripts\detect.js src public --json --platform web
files=28 findings=0
```

## CI

- Versus: PR #9 scalony, https://github.com/Dremaus/Versus/pull/9.
- Versus: PR #10 (draft) poprawia CLI tokenów, https://github.com/Dremaus/Versus/pull/10.
  CLI nie wypisuje już tokenu; zapisuje go do pliku 0600 i pokazuje ścieżkę.
  CodeQL: https://github.com/Dremaus/Versus/actions/runs/47864810508 (pass).
  Alert py/clear-text-logging-sensitive-data dla server/app/security/tokens.py
  nie występuje. Poprzednie odrzucenie alertów w PR #9 zostało zastąpione
  poprawką kodu, bo komentarz # codeql[...] nie wyciszał alertu.
- SignalSend: PR #7 (draft), https://github.com/Dremaus/signalsend/pull/7.
  Checków nie uruchamiano lokalnie; GitHub Actions pokaże wynik po pushu.

## Wdrożenie (2026-12-07, po PR #10)

- Obraz ersus-online:0.5.0 zbudowany z main po scaleniu PR #10 (ID 2575f9ee7371).
- Poprzedni obraz zachowany jako ersus-online:0.5.0-prev (ID 21b7d7b95e99) do rollbacku.
- Kontener ersus: healthy, restart unless-stopped; https://dremauslab.pl/versus/ready 200, UI 200.
- CLI w kontenerze: plik 0600, stdout bez tokenu, metadane aplikacji i zakresów obecne; pliki testowe usunięte.
- Rollback: docker tag versus-online:0.5.0-prev versus-online:0.5.0 i sudo docker compose -f /opt/versus/docker-compose.yml up -d.

## Czego nie sprawdzono

- Brak testu współbieżności budżetu (H1 w `THREAT_MODEL.md`).
- Brak testu kanarka PII w logach i backupach Versus.
- SignalSend demo z prawdziwym Versus nie zostało wykonane; testy używają
  atrapy z licznikiem wywołań i fikcyjnego leada.
- Fleet Tech, OSK Control, SerwisPro, eSkarbonka, Osiedle Admin i ePapug nie
  mają kodu integracji, bo czekają na decyzje właściciela.
