# Start `/versus/` w Dockerze — pomiary i skrócenie (2026-12-08)

Zakres: kontener `server/Dockerfile` na `main` (`a31d241`). Bez zmian `ci.yml`,
API, budki i `repos`; bez nowych zależności; bez Acera, Caddy i sekretów.

## Środowisko

- Windows + Docker Desktop **29.9.2**, kontener `python:3.12-slim`.
- `--cpus 1.0 --memory 512m --read-only`, `/data` i `/tmp` jako tmpfs.
- 3 przebiegi na wariant; `EDGE_PROVIDER=nvidia` z **testowym** kluczem, bez
  wywołań NIM. Brak `EDGE_BOOTH_CORPUS_DIR`.
- Pomiar: `docker run` → pierwsze `/ready` = 200; `healthy` z
  `docker inspect .State.Health.Status`.

## Wyniki

| Metryka | Przed | Po |
| --- | --- | --- |
| `/ready` = 200, mediana | **2,7 s** (2,3–3,1) | **1,6 s** (1,58–1,61) |
| `healthy`, mediana | 5,9 s | 5,75 s |
| import `app.main` | **1275 ms** | **699 ms** |
| `create_app` (poza importem) | 26–76 ms | 35–72 ms (szum) |
| `Storage` + schemat SQLite | 1,4 ms | 2,5 ms |
| profile / klienci / tokeny | < 0,2 ms | < 0,2 ms |
| modele / indeksy | **0 ms** | **0 ms** |
| rozgrzewanie | 0 | 0; LangGraph buduje się przy pierwszej trasie |
| narzut Uvicorna/kontenera | ~1,4 s | ~0,8 s |

`healthy` w szybkim starcie nie spadło mocno, bo pierwszy healthcheck wypada
ok. 5 s — aplikacja jest gotowa wcześniej. Różnica jest w **wolnym starcie**:
gdy aplikacja wstaje po pierwszym checku, stary interwał 30 s przesuwa
„healthy” o kolejne 30 s.

Symulacja zimnego startu (`sleep 50` przed Uvicornem, ten sam limit):

| Wariant | `/ready` | `healthy` |
| --- | --- | --- |
| przed (`interval 30s`, `start_period 20s`) | 52,9 s | **81,6 s** |
| po (`interval 5s`, `start_period 30s`) | 52,2 s | **52,2 s** |

To odpowiada objawowi „~1 min 502”: Caddy widzi kontener, ale healthcheck
oznacza go jako healthy dopiero po kolejnym, odległym checku. Po zmianie
„healthy” pojawia się w tym samym momencie co `/ready` (lub do 5 s później).

## Co zmienione

1. **LangGraph leniwie** (`app/router.py`): import i budowa grafu dopiero przy
   pierwszej trasie, z blokadą na wyścig. `import app.main` nie ciągnie już
   `langgraph` (~0,6 s importu w `-X importtime`).
2. **pypdf/openpyxl leniwie** (`app/agent/files_tools.py`):
   `importlib.util.find_spec` sprawdza dostępność bez importu; moduły ładują się
   przy pierwszym PDF/XLSX. Rejestracja narzędzi i zachowanie bez bibliotek bez
   zmian.
3. **`.pyc` w obrazie** (`server/Dockerfile`): `python -m compileall -q app`.
   `PYTHONDONTWRITEBYTECODE=1` nadal blokuje zapis w read-only, ale Python
   korzysta z gotowych `.pyc`.
4. **Healthcheck**: `interval=5s`, `timeout=3s`, `start-period=30s`,
   `retries=3` w Dockerfile i w `deploy/acer/docker-compose.versus.yml`.
5. **Test**: `server/tests/test_startup_time.py` — budżet **5 s** (lokalnie
   ~1,2 s), brak `langgraph`/`pypdf`/`openpyxl` w `sys.modules` po
   `create_app`, oraz statyczny test healthchecka i `compileall`.
   Pełny zestaw: **431 testów serwera** (4 skipped) i 10 klienta Python — zielone.

## Czego nie zmieniono

- **Modeli lokalnych nie ma** — NIM jest zdalny; `build_provider_clients` tylko
  tworzy klienta HTTP. Ładowanie modeli/indeksów = 0 ms w tej konfiguracji.
- **Korpus budki** (`EDGE_BOOTH_CORPUS_DIR`) nie jest ustawiony w przykładzie
  wdrożenia. Gdy jest ustawiony, `BoothCorpus.load` nadal odbywa się w
  `create_app`; to kandydat na osobną zmianę, jeśli Acer go używa.
- **API, budka, repos, `ci.yml`, Caddy** — bez zmian.

## Reprodukcja

```bash
docker build -t versus-fast:test server

docker run -d --name versus-start \
  -p 127.0.0.1:18089:8088 \
  --read-only \
  --tmpfs /data:rw,size=64m,mode=1777 \
  --tmpfs /tmp:rw,size=64m,mode=1777 \
  --cpus 1.0 --memory 512m \
  -e EDGE_PROVIDER=nvidia -e NVIDIA_API_KEY=test \
  -e EDGE_APP_PROFILES_FILE=/data/app-profiles.json \
  -e EDGE_TOKENS_FILE=/data/tokens.json \
  -e EDGE_DB_FILE=/data/versus.db \
  -e EDGE_PAIRING_FILE=/data/pairing.json \
  -e EDGE_FILES_DIR=/data/files \
  -e EDGE_SANDBOX_DIR=/data/sandbox \
  versus-fast:test

until curl -fsS http://127.0.0.1:18089/ready >/dev/null; do sleep 0.05; done
docker inspect versus-start --format '{{json .State.Health}}'
docker rm -f versus-start
```

Import: `docker run --rm ... python -X importtime -c "import app.main"`.

## Ograniczenia

- To Docker Desktop na Windows, nie Acer; liczby bezwzględne będą inne.
- Obraz był ciepły (warstwy lokalne); zimny pull/CPU Acera może być wolniejszy.
- Nie odtwarzano dokładnie 1 min 502 — pokazano mechanizm na symulowanym
  wolnym starcie.
- Brak prawdziwego NIM i korpusu budki; test na danych fikcyjnych.
