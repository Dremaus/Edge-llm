# Podłączanie produktów do Versus

Ten dokument opisuje podłączenie jednego produktu z Acera do asystenta Versus.
Skrypt `deploy/acer/connect-product.sh` działa na rzeczywistym układzie:

- jeden compose: `/opt/fleet/compose/docker-compose.yml`, projekt `fleet-home`;
- env produktów: `/opt/fleet/compose/<aplikacja>.env`;
- Versus: `/opt/versus/docker-compose.yml` i dane `/opt/versus/data`
  (w kontenerze `/data`).

Nie ma plików `/opt/fleet/compose/<aplikacja>.yml`.

## Mapa aplikacji

| Aplikacja | Usługa compose | Plik env | Gotowe |
| --- | --- | --- | --- |
| `signalsend` | `signalsend` | `signalsend.env` | tak |
| `signalsend-demo` | `signalsend-demo` | `signalsend-demo.env` | tak |
| `osk` | `osk-control` | `osk.env` | tak |
| `serwispro` | `serwispro` | `serwispro.env` | nie — potrzebny PR w home-server |
| `eskarbonka` | `eskarbonka` | `eskarbonka.env` | nie — potrzebny PR w home-server |
| `epapug` | `epapug` | `epapug.env` | nie — potrzebny PR w home-server |
| `osiedle` | `osiedle-demo` | `osiedle-demo.env` | nie — potrzebny PR w home-server |

Fleet Tech nie działa na Acerze. Skrypt odmawia z komunikatem i niczego nie
zmienia.

„Gotowe” oznacza, że usługa ma w compose `env_file` wskazujący dokładnie ten
plik. Skrypt sprawdza to przez:

```bash
docker compose -p fleet-home -f /opt/fleet/compose/docker-compose.yml \
  config --no-interpolate --format json
```

`--no-interpolate` jest potrzebne: bez niego Compose 2.40.3 rozwija
`env_file` do `environment` i usuwa klucz `env_file` z wyniku.

Jeśli `env_file` brakuje albo wskazuje inny plik, `--apply` kończy się przed
kopią zapasową i przed utworzeniem tokenu:

```text
Potrzebny PR w home-server dodający env_file. Nic nie zmieniono.
```

## Trzy polecenia na produkt

Poniżej `signalsend` zastąp jedną z nazw z tabeli.

```bash
cd <katalog-repozytorium>/deploy/acer

# 1. Plan. Tylko czyta compose i kontener Versus; zero tokenów i zmian.
./connect-product.sh signalsend --dry-run

# 2. Wdrożenie. Jeśli docker wymaga sudo, dodaj sudo.
./connect-product.sh signalsend --apply

# 3. Wycofanie. Przywraca kopie i unieważnia token.
./connect-product.sh signalsend --rollback
```

`--dry-run` jest domyślne. Samo `./connect-product.sh signalsend` nic nie zmienia.

## Co pokazuje `--dry-run`

- `APP`, usługę, compose i plik env.
- `env_file: ... (tak)` albo `(NIE — potrzebny PR w home-server)`.
- Czy kontener `versus` ma już `EDGE_APP_PROFILES_FILE=/data/app-profiles.json`.
- Czy w env produktu jest token (`jest` / `brak`), bez pokazywania wartości.
- `DRY-RUN: nic nie zmieniono`.

To jest bezpieczny test do uruchomienia na Acerze przed `--apply`.

## Co robi `--apply`

1. Sprawdza `env_file` w
   `docker compose -p fleet-home -f /opt/fleet/compose/docker-compose.yml config --no-interpolate`.
   Brak zgodności zatrzymuje skrypt przed jakimikolwiek zmianami i przed tokenem.
2. Sprawdza, czy kontener `versus` ma
   `EDGE_APP_PROFILES_FILE=/data/app-profiles.json`. Jeśli nie:
   - kopiuje `/opt/versus/docker-compose.yml` do backupu,
   - dopisuje zmienną w sekcji `environment` usługi `versus`,
   - uruchamia `docker compose -f /opt/versus/docker-compose.yml up -d`,
   - sprawdza, że kontener ma teraz tę zmienną.
3. Tworzy kopię `app-profiles.json` i env produktu w
   `/opt/fleet/backups/product-connect/<aplikacja>/`.
4. Dopisuje albo zamienia tylko profil tego produktu. Plik profili jest
   zapisywany jako `0644`; przy uruchomieniu z `sudo` nowy plik dostaje
   właściciela `10001:10001`, żeby kontener Versus mógł go czytać.
5. Jeśli env produktu nie ma tokenu, tworzy token usługowy w kontenerze
   `versus`:

   ```bash
   python -m app.security.tokens add-service <aplikacja> "<nazwa>" --scopes chat
   ```

   Token trafia wyłącznie do env produktu. Skrypt nie wypisuje go na ekran,
   do logu ani do stanu. W stanie `0600` zapisuje tylko `TOKEN_ID`.
6. Zapisuje w env produktu URL i token, z prawami `0600`.
7. Restartuje tylko produkt:

   ```bash
   docker compose -p fleet-home -f /opt/fleet/compose/docker-compose.yml \
     up -d --no-deps <usługa>
   ```

   Bez `--env-file`. Compose czyta env_file sam; `--env-file` służy tylko do
   interpolacji i nie wstrzykuje zmiennych do kontenera.
8. Sprawdza health kontenera i to, że w `docker inspect` jest klucz URL
   (np. `VERSUS_URL`). Skrypt porównuje tylko nazwę klucza i wartość URL;
   nigdy nie wypisuje tokenu.
9. Wykonuje krótkie zapytanie z wnętrza kontenera Versus (`GET /v1/models` i
   `POST /v1/chat/completions` z `model: "auto"`). Host nie musi rozwiązywać
   nazwy `versus`.
10. Wypisuje `PRODUCT <aplikacja>: OK` albo `FAIL` z powodem.

Kolejne `--apply` jest idempotentne: nie tworzy drugiego tokenu i nie nadpisuje
pierwszej kopii.

## Co robi `--rollback`

- Przywraca `app-profiles.json` i env produktu z pierwszej kopii.
- Jeśli plik nie istniał przed `--apply`, usuwa go.
- Unieważnia token utworzony przez skrypt.
- Restartuje produkt.
- Jeśli skrypt zmienił `/opt/versus/docker-compose.yml`, przywraca kopię i
  uruchamia `docker compose -f /opt/versus/docker-compose.yml up -d`.
- Usuwa stan rollbacku.

Jeśli unieważnienie tokenu albo przywrócenie compose Versus się nie uda, pliki
produktu wracają, ale stan zostaje. Skrypt kończy się błędem; po poprawieniu
problemu uruchom `--rollback` ponownie.

## Nazwy zmiennych

| Aplikacja | URL | Token |
| --- | --- | --- |
| `signalsend` | `VERSUS_URL` | `VERSUS_TOKEN` |
| `signalsend-demo` | `VERSUS_URL` | `VERSUS_TOKEN` |
| `osk` | `OSK_VERSUS_URL` | `OSK_VERSUS_TOKEN` |
| `serwispro` | `SERWISPRO_VERSUS_URL` | `SERWISPRO_VERSUS_TOKEN` |
| `eskarbonka` | `ESKARBONKA_VERSUS_URL` | `ESKARBONKA_VERSUS_TOKEN` |
| `epapug` | `EPAPUG_VERSUS_URL` | `EPAPUG_VERSUS_TOKEN` |
| `osiedle` | `OSIEDLE_VERSUS_URL` | `OSIEDLE_VERSUS_TOKEN` |

Każdy URL ma wartość `http://versus:8088`.

SignalSend i OSK mają już klienta, który czyta te zmienne. Pozostałe produkty
nie mają jeszcze kodu klienta Versus w lokalnych repozytoriach — skrypt
przygotuje profil i env, ale produkt zacznie korzystać z asystenta dopiero po
dodaniu odczytu zmiennych po jego stronie.

## `fleet-update.sh`

`fleet-update.sh` uruchamia:

```bash
docker compose -p fleet-home -f /opt/fleet/compose/docker-compose.yml up -d
```

Compose czyta pliki `env_file` przy każdym uruchomieniu, więc zmienne zapisane
przez `connect-product.sh` przetrwają aktualizację. Warunkiem jest wpis
`env_file` w usłudze; dlatego `--apply` odmawia pracy, gdy go brakuje.

## Limity i dane

Każdy profil produktu ma:

- `rate_per_min: 3`
- `tokens_per_min: 800`
- `daily_tokens: 20000`
- `daily_calls: 100`

Suma siedmiu profili to 21 RPM, 5 600 TPM i 700 wywołań dziennie. Mieści się w
limicie Groq 30 RPM, 8 000 TPM i 1 000 wywołań dziennie. Serwer zwraca `429` z
nagłówkiem `Retry-After`, gdy limit minutowy albo dzienny jest wyczerpany.

Profile z `data_class: "production"` mogą wskazywać wyłącznie
`provider: "groq"`. Próba ustawienia NVIDIA albo innego dostawcy zatrzymuje
start serwera. Profile `osk` i `signalsend-demo` mają `data_class: "demo"`.

Plik `deploy/acer/app-profiles.products.json` nie zawiera sekretów ani
fallbacku do NVIDIA. Klucz Groq nadal jest tylko w `versus.env`.

## Sprawdzenie po wdrożeniu

```bash
docker ps --filter name=signalsend
docker logs --tail 50 signalsend
docker exec versus python -m app.security.tokens list
docker compose -p fleet-home -f /opt/fleet/compose/docker-compose.yml config --format json >/dev/null
```

W logach produktu nie może być tokenu. Jeśli produkt nie czyta jeszcze env,
asystent w produkcie pozostanie wyłączony, mimo że test skryptu przechodzi.

## Rollback awaryjny bez skryptu

Kopie są w `/opt/fleet/backups/product-connect/<aplikacja>/`, a stan w
`/opt/fleet/state/product-connect/<aplikacja>.state`. Po ręcznym przywróceniu
plików unieważnij token:

```bash
docker exec versus python -m app.security.tokens revoke <TOKEN_ID>
docker compose -p fleet-home -f /opt/fleet/compose/docker-compose.yml \
  up -d --no-deps <usługa>
```

Jeśli był zmieniany compose Versus, przywróć
`/opt/fleet/backups/product-connect/<aplikacja>/versus-docker-compose.yml` na
`/opt/versus/docker-compose.yml` i uruchom:

```bash
docker compose -f /opt/versus/docker-compose.yml up -d
```

## Najczęstsze błędy

- `Potrzebny PR w home-server dodający env_file` — dodaj `env_file` do usługi
  w `/opt/fleet/compose/docker-compose.yml`. Skrypt nic nie zmienił.
- `Fleet Tech nie działa na Acerze` — ten produkt nie jest częścią układu Acera.
- `po restarcie Versus nadal nie ma EDGE_APP_PROFILES_FILE` — compose Versus
  nie został poprawnie zmieniony albo kontener nie został odtworzony.
- `brak <klucz> w kontenerze` — compose nie wstrzyknął env_file; sprawdź wpis
  w usłudze i `docker compose -p fleet-home -f /opt/fleet/compose/docker-compose.yml config`.
- `product health: ...` — kontener nie wstał; sprawdź `docker logs`.
- `assistant status/query: FAIL` — Versus nie odpowiada, token nie działa albo
  model odrzucił zapytanie; sprawdź limity i logi Versus.
