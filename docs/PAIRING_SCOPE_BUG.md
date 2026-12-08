# Błąd zakresów `repos` przy parowaniu (0.6.4–0.6.9)

## Co było nie tak

`PairingManager.redeem` po znalezieniu kodu brał zakresy z **ostatniego kodu
w pliku**, a nie z kodu, który właśnie wymieniano:

```python
# przed poprawką
record, token = self._tokens.create(..., scopes=entry.get("scopes") or [])
# po poprawce
record, token = self._tokens.create(..., scopes=match.get("scopes") or [])
```

Efekt: przy kilku aktywnych kodach o **różnych zakresach** urządzenie mogło
dostać `repos`, którego nie miało, albo stracić `repos`, które miało.

- Wprowadzone: commit `f3cf9af` (PR #18, merge `60594e8`), wdrożone od
  **0.6.4**.
- Obecne do **0.6.9** włącznie.
- Naprawione: commit `562d923` (PR #27), wdrożone jako **0.6.10**.

Warunek wystąpienia: **co najmniej dwa aktywne kody parowania jednocześnie**
i różne zakresy (np. jeden `new --repos`, drugi `new` bez flagi). Jeden kod albo
wszystkie kody z tym samym zestawem zakresów — bez skutku. Kody są jednorazowe
i ważne 10 minut; znaczenie mają tokeny już wydane.

## Sprawdzenie na Acerze (tylko odczyt)

Właściciel może sprawdzić wyłącznie listę tokenów — **bez czytania
`tokens.json`**:

```bash
docker exec -it versus python -m app.security.tokens list
```

Na wyjściu są m.in. `id`, `kind=device`, `scopes=...`, data i nazwa urządzenia.
Szukać:

- urządzenia innego niż zaufany telefon właściciela, które ma `scopes=repos`,
- zaufanego telefonu właściciela, który **nie** ma `repos`, choć powinien.

Sama lista nie pokazuje, z którego kodu powstało urządzenie — to trzeba ocenić
po nazwie/dacie i znanych parach.

## Co zrobić

Tylko po potwierdzeniu na liście; poniższe komendy wykonuje właściciel
samodzielnie (w tym zadaniu nic nie uruchamiano na Acerze):

```bash
# urządzenie ma repos, ale nie powinno
docker exec -it versus python -m app.security.tokens revoke-scope <ID> repos

# zaufany telefon właściciela nie ma repos, a powinien
docker exec -it versus python -m app.security.tokens grant <ID> repos
```

Po zmianie ponownie:

```bash
docker exec -it versus python -m app.security.tokens list
```

Jeśli `repos` ma **nieznane lub niebudzące zaufania** urządzenie, bezpieczniej
unieważnić całe urządzenie i sparować właściciela od nowa:

```bash
docker exec -it versus python -m app.security.tokens revoke <ID>
```

`grant`/`revoke-scope` działają od razu (TokenStore przeładowuje plik po mtime);
nie trzeba restartować kontenera ani czytać plików tokenów.

## Po 0.6.10

Nowe kody używają właściwego, dopasowanego zakresu. Istniejące tokeny nie zmieniają
się automatycznie — dlatego lista powyżej pozostaje jedynym potrzebnym
sprawdzeniem. Nie ma potrzeby ponownego parowania tylko z powodu tej poprawki.
