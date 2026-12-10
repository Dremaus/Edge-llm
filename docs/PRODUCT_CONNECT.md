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

## Fleet Tech na VPS

Fleet Tech nie działa na Acerze i nie ma go w usługach `fleet-home`. Jego
publiczny Versus to `https://dremauslab.pl/versus`.

Token usługowy tworzy właściciel na VPS, nie `connect-product.sh`:

```bash
docker exec versus python -m app.security.tokens add-service fleettech "Fleet Tech" --scopes chat --out /tmp/fleettech.token
```

Token jest w pliku `0600` w kontenerze. Przenieś go do env aplikacji Fleet Tech,
usuń plik i nie wklejaj tokenu do repo, czatu ani logów. Po stronie Fleet Tech
ustaw `VERSUS_URL=https://dremauslab.pl/versus` oraz `VERSUS_TOKEN` zgodnie z
nazwami, których używa klient Fleet Tech.

`connect-product.sh fleettech` celowo odmawia: skrypt obsługuje wyłącznie
usługi z `/opt/fleet/compose/docker-compose.yml` na Acerze, a Fleet Tech jest
osobnym wdrożeniem na VPS. Dzięki temu nie powstanie token ani wpis w compose
Acera.

## Publiczne demo

Demo jest domyślnie wyłączone. Bez `VERSUS_PUBLIC_DEMO=1` interaktywna strona
`/demo/chat` i API `/v1/demo/chat` zwracają 404. Dotychczasowe statyczne demo
`/demo` i `/demo/*` nadal działa bez zmian. Po włączeniu flagi statyczne demo
też zostaje, a interaktywne jest dostępne pod `/demo/chat`.

### Włączenie na Acerze

W `/opt/versus/versus.env` (0600) ustaw flagę i jeden model z allowlisty:

```bash
VERSUS_PUBLIC_DEMO=1
VERSUS_PUBLIC_DEMO_MODEL=qwen/qwen3.8-27b
VERSUS_PUBLIC_DEMO_RATE_PER_MIN=3
VERSUS_PUBLIC_DEMO_BURST=2
VERSUS_PUBLIC_DEMO_GLOBAL_RPM=5
VERSUS_PUBLIC_DEMO_TOKENS_PER_MIN=1500
VERSUS_PUBLIC_DEMO_DAILY_CALLS=200
```

Następnie odtwórz kontener Versus:

```bash
docker compose -f /opt/versus/docker-compose.yml up -d
```

Dozwolone modele (`VERSUS_PUBLIC_DEMO_MODEL`): `qwen/qwen3.8-27b` (Groq),
`nvidia/nemotron-3.5-bolt-e4b`, `nvidia/nemotron-3-ultra-550b-a55b` (NVIDIA)
oraz `qwen3.5:4b` (lokalna Ollama). Wybierany jest dokładnie jeden model. Wartość
spoza listy albo brak klucza dostawcy daje `503` z komunikatem
„Asystent chwilowo niedostępny”, bez fallbacku na inny model.

Pozostałe limity:

```bash
VERSUS_PUBLIC_DEMO_MAX_TOKENS=300
VERSUS_PUBLIC_DEMO_MAX_CHARS=1200
VERSUS_PUBLIC_DEMO_MAX_MESSAGES=6
VERSUS_PUBLIC_DEMO_TIMEOUT_S=30
```

`VERSUS_PUBLIC_DEMO_RATE_PER_MIN` i `VERSUS_PUBLIC_DEMO_BURST` obowiązują per
IP. `VERSUS_PUBLIC_DEMO_GLOBAL_RPM` (max 5) i
`VERSUS_PUBLIC_DEMO_TOKENS_PER_MIN` (max 1500) są wspólne dla całego demo.
`VERSUS_PUBLIC_DEMO_DAILY_CALLS` (max 200) to globalny limit na dobę. Po
przekroczeniu API zwraca `429` z `Retry-After`, a strona pokazuje „Asystent
chwilowo niedostępny”.

Budżet Groq jest wspólny: 30 RPM, 8 000 TPM i 1 000 zapytań dziennie. Siedem
profili produktów zajmuje 21 RPM, 5 600 TPM i 700 wywołań, więc demo dostaje
maksymalnie 5 RPM, 1 500 TPM i 200 wywołań dziennie. Wartości w env mogą być
niższe; powyższe maksima są twardo egzekwowane w kodzie. Dzięki temu demo nie
zabiera zapasu produktom.

Limity per IP i globalne są tylko w pamięci i **zerują się po restarcie**.
Dzienny licznik resetuje się o północy UTC.

Za Caddy `request.client.host` to adres Caddy, a nie użytkownika. Dlatego
`X-Forwarded-For` jest używany tylko wtedy, gdy bezpośredni peer jest na liście
`VERSUS_TRUSTED_PROXIES` (IP lub CIDR, po przecinku). Domyślnie są to
`127.0.0.1,::1`. Jeśli Caddy działa w kontenerze, dopisz jego adres lub CIDR;
bez tego wszyscy użytkownicy dzielą limit jednego adresu Caddy.

Przed włączeniem flagi sprawdź łańcuch proxy:

```bash
docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' caddy cloudflared
```

Następnie wpisz adresy do `VERSUS_TRUSTED_PROXIES`, np.
`VERSUS_TRUSTED_PROXIES=172.18.0.2,172.18.0.3`, i zrestartuj Versus. Kolejność
ustalania IP klienta:

1. Jeśli bezpośredni peer jest zaufany i przyszedł `CF-Connecting-IP`, bierzemy
   ten adres (Cloudflare ustawia go dla cloudflared/Caddy).
2. Inaczej bierzemy **prawy skrajny niezaufany hop** z `X-Forwarded-For`,
   pomijając zaufane proxy.
3. Nigdy nie bierzemy lewego skrajnego hopu, bo klient może go podrobić.

Jeśli peer nie jest zaufany, `CF-Connecting-IP` i `X-Forwarded-For` są ignorowane.
Gdy lista jest pusta lub nie zawiera Caddy/cloudflared, wszyscy trafiają do
jednego kubełka adresu proxy. Ustawienie ma sens tylko wtedy, gdy Caddy i
cloudflared rzeczywiście przekazują lub nadpisują te nagłówki. Jeśli
cloudflared stoi przed Caddy, jego adres też musi być na liście, żeby prawy
skrajny hop nie został potraktowany jako klient.

Demo nie wymaga parowania ani tokenu urządzenia, nie ma dostępu do plików,
repozytoriów, pamięci ani narzędzi i nie zapisuje rozmów, plików ani treści w
logach. Nie podawaj tam danych osobowych.

### Caddy

Publiczny adres to `https://dremauslab.pl/versus`. Jeśli istniejący route Caddy
przekazuje całe `/versus/*` do `versus:8088` i zdejmuje prefiks (`handle_path`),
demo działa bez zmian. Jeśli Caddy ma tylko wybrane ścieżki, trzeba dodać
trasę (opis, nie zmiana w tym PR):

```caddyfile
handle_path /versus/demo/chat* {
    reverse_proxy versus:8088
}
handle_path /versus/v1/demo/* {
    reverse_proxy versus:8088
}
```

Statyczne `/versus/demo` zwykle już działa przez istniejący route. `handle_path`
musi zdjąć `/versus`, bo aplikacja oczekuje `/demo/chat` i `/v1/demo/chat`.
Bez zdejmowania prefiksu trzeba użyć odpowiedniego `uri strip_prefix /versus`.

## Poranna lista właściciela

1. **Stan wszystkich produktów** (tylko odczyt, bez tokenów i zmian):

   ```bash
   cd <katalog-repozytorium>/deploy/acer
   ./connect-product.sh --check-all
   ```

   Tabela pokazuje `env_file` (tak/NIE), token w env (`jest`/`brak`, bez
   wartości), profil w `app-profiles.json` i stan kontenera. `NIE` przy
   `env_file` oznacza, że najpierw potrzebny jest PR w home-server.

2. **Pilot OSK**, potem kolejne produkty — po jednym:

   ```bash
   sudo ./connect-product.sh osk --dry-run
   sudo ./connect-product.sh osk --apply
   # po sprawdzeniu OSK:
   sudo ./connect-product.sh signalsend --dry-run
   sudo ./connect-product.sh signalsend --apply
   ```

   Nie uruchamiaj `--apply` dla wszystkich naraz. Najpierw OSK na fikcyjnych
   danych, potem SignalSend i kolejne produkty.

3. **Sprawdź status produktu** po `--apply`, np. właściwy endpoint
   `/api/.../status` (dla OSK `/api/health`):

   ```bash
   curl -fsS http://<produkt>/api/.../status
   ```

4. **Jeśli produkt nie działa**, wycofaj tylko ten produkt:

   ```bash
   sudo ./connect-product.sh <aplikacja> --rollback
   ```

   Rollback przywraca profil, env i compose Versus oraz unieważnia token
   utworzony przez skrypt.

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
