# Podłączanie produktów do Versus

Ten dokument opisuje podłączenie jednego produktu do asystenta Versus na Acerze.
Skrypt `deploy/acer/connect-product.sh` robi to samo, co ręczna procedura z
`docs/APP_PROFILES_SETUP.md`, ale z kopią zapasową, testem i rollbackiem.

## Co jest potrzebne

- Versus działa w kontenerze `versus` i odpowiada pod `http://versus:8088`
  w sieci `fleet-home`.
- Produkt ma plik compose w `/opt/fleet/compose/<aplikacja>.yml` i env w
  `/opt/fleet/compose/<aplikacja>.env`. Plik compose produktu musi wskazywać
  ten env przez `env_file:`; skrypt nie edytuje compose.
- Na hoście są `python3`, `docker` i `bash`. Jeśli `docker` wymaga
  `sudo`, poprzedź nim polecenia `--apply` i `--rollback`.
- Klucz Groq jest wyłącznie w `/opt/fleet/compose/versus.env`. Skrypt go nie
  czyta i nie zapisuje.

Plik `deploy/acer/docker-compose.versus.yml` ustawia ścieżkę profili:

```yaml
EDGE_APP_PROFILES_FILE: /data/app-profiles.json
```

To jest ścieżka, nie sekret. Na hoście profile trafiają do
`/opt/versus/data/app-profiles.json`. Plik profili ma tryb `0644`, bo nie
zawiera sekretów, a kontener Versus czyta go jako inny użytkownik. Env produktu
i kopie zapasowe mają `0600`.

## Trzy polecenia na produkt

Poniżej `signalsend` zastąp jedną z nazw: `signalsend`, `osk`, `serwispro`,
`eskarbonka`, `epapug`, `osiedle`, `fleettech`.

```bash
cd <katalog-repozytorium>/deploy/acer

# 1. Plan: pokazuje ścieżki i nazwy env, niczego nie zmienia.
./connect-product.sh signalsend --dry-run

# 2. Wdrożenie: backup, profil, token, restart produktu, test.
sudo ./connect-product.sh signalsend --apply

# 3. Wycofanie: przywraca backup, unieważnia token, restartuje produkt.
sudo ./connect-product.sh signalsend --rollback
```

`--dry-run` jest domyślne. Samo `./connect-product.sh signalsend` nic nie zmienia.

## Co robi `--apply`

1. Sprawdza, że w `app-profiles.products.json` jest profil produktu.
2. Tworzy kopię `app-profiles.json` i env produktu w
   `/opt/fleet/backups/product-connect/<aplikacja>/`.
3. Dopisuje albo zamienia tylko profil tego produktu. Pozostałe profile
   zostają bez zmian. Versus przeładowuje plik przy zmianie mtime, więc nie
   trzeba go restartować; router czyta aktualny profil przy każdym zapytaniu.
   Model z profilu trafia do dostawcy z profilu, a brak klienta Groq kończy się
   błędem `503`, nie cichym fallbackiem do NVIDIA.
4. Jeśli env produktu nie ma jeszcze tokenu, tworzy token usługowy w kontenerze
   `versus`:

   ```bash
   python -m app.security.tokens add-service <aplikacja> "<nazwa>" --scopes chat
   ```

   Token jest zapisywany wyłącznie do env produktu. Skrypt nie wypisuje go na
   ekran, do logu ani do stanu. W stanie 0600 zapisuje tylko `TOKEN_ID` do
   późniejszego unieważnienia.
5. Ustawia w env produktu parę URL/token (tabela niżej), z prawami `0600`.
6. Restartuje tylko kontener produktu.
7. Sprawdza health kontenera, a następnie wewnątrz kontenera Versus woła
   `GET /v1/models` i krótkie `POST /v1/chat/completions` z `model: "auto"`.
   Host nie musi rozwiązywać nazwy `versus`; token idzie przez stdin.
8. Wypisuje `PRODUCT <aplikacja>: OK` albo `FAIL` z powodem.

Kolejne uruchomienie `--apply` jest idempotentne: nie tworzy drugiego tokenu i
nie nadpisuje pierwszej kopii zapasowej.

## Co robi `--rollback`

- Przywraca `app-profiles.json` i env produktu z pierwszej kopii.
- Jeśli plik nie istniał przed `--apply`, usuwa go.
- Unieważnia token utworzony przez skrypt.
- Restartuje tylko produkt i usuwa stan rollbacku.

Jeśli unieważnienie tokenu się nie uda, pliki wracają, ale stan zostaje i
skrypt kończy się błędem. Wtedy trzeba poprawić problem i uruchomić
`--rollback` ponownie.

## Nazwy env i usług

| Aplikacja | URL | Token | Usługa compose |
| --- | --- | --- | --- |
| signalsend | `VERSUS_URL` | `VERSUS_TOKEN` | `signalsend` |
| osk | `OSK_VERSUS_URL` | `OSK_VERSUS_TOKEN` | `osk` |
| serwispro | `SERWISPRO_VERSUS_URL` | `SERWISPRO_VERSUS_TOKEN` | `serwispro` |
| eskarbonka | `ESKARBONKA_VERSUS_URL` | `ESKARBONKA_VERSUS_TOKEN` | `eskarbonka` |
| epapug | `EPAPUG_VERSUS_URL` | `EPAPUG_VERSUS_TOKEN` | `epapug` |
| osiedle | `OSIEDLE_VERSUS_URL` | `OSIEDLE_VERSUS_TOKEN` | `osiedle-admin` |
| fleettech | `FLEETTECH_VERSUS_URL` | `FLEETTECH_VERSUS_TOKEN` | `fleet-tech` |

Każdy URL ma wartość `http://versus:8088`.

Nazwy plików compose i usług w tabeli to wartości domyślne. Jeśli produkt ma
inny plik albo inną nazwę usługi, popraw `compose_file_for` i `service_name`
w skrypcie przed `--apply`.

SignalSend i OSK mają już klienta, który czyta te zmienne. Pozostałe produkty
nie mają jeszcze kodu klienta Versus w lokalnych repozytoriach. Dla nich skrypt
przygotowuje profil i env, ale produkt zacznie korzystać z asystenta dopiero po
dodaniu odczytu tych zmiennych po jego stronie. Nie zmieniaj nazw env w
produkcie bez zmiany mapy w skrypcie.

## Limity i dane

Każdy profil produktu ma:

- `rate_per_min: 3`
- `tokens_per_min: 800`
- `daily_tokens: 20000`
- `daily_calls: 100`

Suma siedmiu profili to 21 RPM, 5 600 TPM i 700 wywołań dziennie. Mieści się w
limicie Groq 30 RPM, 8 000 TPM i 1 000 wywołań dziennie. Serwer zwraca `429` z
nagłówkiem `Retry-After`, gdy limit minutowy albo dzienny jest wyczerpany.

Profile z `data_class: "production"` mogą wskazywać wyłącznie `provider:
"groq"`. Próba ustawienia NVIDIA albo innego dostawcy zatrzymuje start serwera.
Profil OSK ma `data_class: "demo"`, bo pilot działa na fikcyjnych danych.
Router sprawdza aktualne profile przy każdym zapytaniu i przy konflikcie
modelu między profilami zwraca `503` zamiast wybierać dostawcę po cichu.

Plik `deploy/acer/app-profiles.products.json` nie zawiera sekretów ani
fallbacku do NVIDIA. Klucz Groq nadal jest tylko w `versus.env`.

## Sprawdzenie po wdrożeniu

```bash
docker ps --filter name=signalsend
docker logs --tail 50 signalsend
docker exec versus python -m app.security.tokens list
```

W logach produktu nie może być tokenu. Jeśli produkt nie czyta jeszcze env,
asystent w produkcie pozostanie wyłączony, mimo że test skryptu przechodzi.

## Rollback awaryjny bez skryptu

Kopie są w `/opt/fleet/backups/product-connect/<aplikacja>/`, a stan w
`/opt/fleet/state/product-connect/<aplikacja>.state`. Nie edytuj env ręcznie,
jeśli możesz użyć `--rollback`. Po ręcznym przywróceniu plików unieważnij token:

```bash
docker exec versus python -m app.security.tokens revoke <TOKEN_ID>
docker compose --env-file /opt/fleet/compose/<aplikacja>.env \
  -f /opt/fleet/compose/<aplikacja>.yml up -d <usługa>
```

## Najczęstsze błędy

- `brak profilu <aplikacja>` — sprawdź, czy `app-profiles.products.json` leży
  obok skryptu, albo ustaw `VERSUS_PRODUCT_PROFILES`.
- `brak pliku compose` — nazwa pliku nie zgadza się z mapą usług.
- `product health: ...` — kontener nie wstał; sprawdź `docker logs`.
- `assistant status/query: FAIL` — Versus nie odpowiada, token nie działa albo
  model odrzucił zapytanie; sprawdź limity i logi Versus.
