# Wdrożenie Versus Online na VPS

Cel: serwer działa 24/7, publiczny HTTPS, klucz NVIDIA poza repo, dane w wolumenie.

Dla istniejącego Acera (Cloudflare Tunnel + `/versus/`) zobacz [ACER.md](ACER.md);
ten dokument opisuje czysty VPS/Docker.

## Wymagania

- Ubuntu 24.04 VPS (2 vCPU, 2 GB RAM wystarczy — modele są w NIM),
- Docker 27+ i Docker Compose,
- domena (np. `versus.example.com`) albo Cloudflare Tunnel / Tailscale Funnel,
- klucz NVIDIA z dostępem do modeli z `docs/ONLINE.md`,
- opcjonalny `GITHUB_TOKEN` (read-only) dla przeglądarki repozytoriów.

## 1. Klonowanie

```bash
git clone https://github.com/Dremaus/Versus.git
cd Versus
```

## 2. Sekrety

Utwórz `server/.env.online` na VPS (plik jest w `.gitignore`):

```bash
cp server/.env.online.example server/.env.online
chmod 600 server/.env.online
```

Uzupełnij:

```dotenv
NVIDIA_API_KEY=nvapi-...
GITHUB_TOKEN=github_pat_...
GITHUB_USER=Dremaus
EDGE_PROVIDER=nvidia
EDGE_MAIN_MODEL=nvidia/nemotron-3-ultra-550b-a55b
EDGE_VISION_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
EDGE_CODE_MODEL=poolside/laguna-xs-2.1
EDGE_PUBLIC_URL=https://dremauslab.pl/versus/
EDGE_RATE_PER_MIN=60
EDGE_MAX_BODY_BYTES=8388608
```

Nie wklejaj klucza do `docker-compose.yml` ani do historii shella.

## 3. Start

```bash
docker compose -f deploy/docker-compose.online.yml up -d --build
docker compose -f deploy/docker-compose.online.yml ps
```

Serwer nasłuchuje tylko na `127.0.0.1:8088`. Sprawdź:

```bash
curl -fsS http://127.0.0.1:8088/health
curl -fsS http://127.0.0.1:8088/ready | jq
```

## 4. HTTPS (Caddy)

Zainstaluj Caddy na hoście:

```bash
sudo apt install -y caddy
sudo cp deploy/Caddyfile.example /etc/caddy/Caddyfile
sudo nano /etc/caddy/Caddyfile   # podmień edge.example.com
sudo systemctl reload caddy
```

Caddy sam pobiera certyfikat. Dla SSE jest `flush_interval -1` — nie dodawaj
kompresji ani buforowania przed `/v1/chat/completions`.

Alternatywa: Tailscale Funnel:

```bash
tailscale funnel --bg --https=443 --set-path=/versus http://127.0.0.1:8088
```

## 5. Parowanie

Kod jednorazowy generuje się w kontenerze:

```bash
docker compose -f deploy/docker-compose.online.yml exec versus \
  python -m app.security.pairing new
```

Kod jest ważny 10 minut. Tokeny i historia są w wolumenie `ersus-data`.

Ręczny token:

```bash
docker compose -f deploy/docker-compose.online.yml exec versus \
  python -m app.security.tokens add "Telefon"
```

CLI zapisuje token do nowego pliku z uprawnieniami 0600 (domyślnie `token-<id>.txt` obok pliku tokenów) i pokazuje tylko ścieżkę. Opcjonalnie wskaż plik przez `--out <ścieżka>`. Po przekazaniu tokenu operator usuwa plik.

Unieważnienie:

```bash
docker compose -f deploy/docker-compose.online.yml exec versus \
  python -m app.security.tokens revoke <id>
```

## 6. Aktualizacja

```bash
git pull
docker compose -f deploy/docker-compose.online.yml up -d --build
docker compose -f deploy/docker-compose.online.yml ps
```

Dane w wolumenie zostają.

## 7. Backup

```bash
docker run --rm -v versus_ersus-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/versus-data-$(date +%F).tgz -C /data .
```

Odtworzenie:

```bash
docker run --rm -v versus_ersus-data:/data -v "$PWD":/backup alpine \
  tar xzf /backup/versus-data-YYYY-MM-DD.tgz -C /data
```

## 8. Logi i zdrowie

```bash
docker compose -f deploy/docker-compose.online.yml logs -f --tail=100
docker inspect --format '{{.State.Health.Status}}' $(docker compose -f deploy/docker-compose.online.yml ps -q versus)
```

Healthcheck co 30 s sprawdza `/health`. `restart: unless-stopped` podnosi kontener
po awarii. Watchdog Windows nie jest potrzebny na Linuksie.

## 9. Bezpieczeństwo

- Kontener działa jako użytkownik `versus` (UID 10001), nie root.
- `cap_drop: ALL`, `no-new-privileges`, port tylko na `127.0.0.1`.
- Klucz w `server/.env.online` z `chmod 600`; nie w image.
- `.dockerignore` nie wrzuca `.venv`, `.data`, testów ani logów.
- Obrazy mają być aktualizowane; `pip-audit`/Trivy w CI.
- Nie wystawiaj `8088` bezpośrednio; używaj Caddy/Tailscale.

## 10. Rollback

```bash
git log --oneline -5
git checkout <poprzedni-commit>
docker compose -f deploy/docker-compose.online.yml up -d --build
```

Jeśli problem jest w danych, przywróć backup z kroku 7. Nie usuwaj wolumenu bez
kopii — zawiera tokeny i historię rozmów.

## 11. Docker Desktop + antywirus / proxy TLS

Na komputerze z Avast/Zscaler (TLS inspection) kontener może zgłosić
`CERTIFICATE_VERIFY_FAILED` przy `pip` lub połączeniu z NIM. To nie jest błąd
aplikacji — kontener nie zna lokalnego root CA. NaVPS zwykle nie występuje.

Do lokalnego testu wyeksportuj root CA (np. Avast Web/Mail Shield Root) do PEM i:

```bash
docker build \
  --build-arg PIP_TRUSTED_HOSTS="--trusted-host pypi.org --trusted-host files.pythonhosted.org" \
  -t versus-online:0.5.0 server

docker run -d --name versus-test \
  --env-file server/.env.online \
  -e SSL_CERT_FILE=/certs/ca.pem \
  -e REQUESTS_CA_BUNDLE=/certs/ca.pem \
  -v "$PWD/ca.pem:/certs/ca.pem:ro" \
  -p 127.0.0.1:8088:8088 versus-online:0.5.0
```

Nie używaj `--trusted-host` ani wyłączonej weryfikacji TLS na produkcji.
