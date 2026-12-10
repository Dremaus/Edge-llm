# Versus na serwerze Acer

## Stan

- Host: `fleet@192.168.100.119` (LAN), hostname `fleet-home`, Ubuntu 24.04.5.
- Kontener: `versus`, obraz `versus-online:0.5.0`, sieć `fleet-home`, UID 10001.
- Dane: `/opt/versus/data` (wolumen bind), właściciel `10001:10001`.
- Konfiguracja: `/opt/versus/versus.env` (0600), compose `/opt/versus/docker-compose.yml`.
- Publiczny URL: **https://dremauslab.pl/versus/**
- Cloudflare Tunnel (już działający) kieruje `dremauslab.pl` na `localhost:80`.
- Caddy na Acerze ma trasę `/versus/*` → `versus:8088` (bez zmian DNS).
- Nie publikujemy portu 8088 na hoście; Caddy i Versus są w sieci `fleet-home`.
- Repozytorium: https://github.com/Dremaus/Versus (rename z `Edge-llm`, redirecty działają).
- Wydanie: https://github.com/Dremaus/Versus/releases/tag/v0.5.0 (APK + zrzut).
- Obraz zbudowany z `main` po poprawce tytułów rozmów i allowlisty GitHub API.
- Backup danych: `/var/backups/versus-YYYY-MM-DD.tgz`.

## Deploy / aktualizacja

> Zalecana ścieżka to obraz z GHCR (`:<sha7>` z workflow **Versus image**),
> opisany w [DEPLOY_ACER.md](DEPLOY_ACER.md). Lokalny build poniżej jest tylko
> awaryjny.

Z Lenovo (klucz `fleet_vps_admin`):

```powershell
$sshArgs=@('-o','BatchMode=yes','-o','IdentitiesOnly=yes',
  '-i','C:\Users\witek\.ssh\fleet_vps_admin',
  '-o','UserKnownHostsFile=C:\Users\witek\.ssh\fleet_home_known_hosts')

docker save -o $env:TEMP\versus-0.5.0.tar versus-online:0.5.0
scp @sshArgs $env:TEMP\versus-0.5.0.tar fleet@192.168.100.119:/tmp/
ssh @sshArgs "docker load -i /tmp/versus-0.5.0.tar && rm -f /tmp/versus-0.5.0.tar"
ssh @sshArgs "cd /opt/versus && sudo docker compose up -d"
```

Obraz buduje się lokalnie z `server/`:

```powershell
docker build --build-arg PIP_TRUSTED_HOSTS="--trusted-host pypi.org --trusted-host files.pythonhosted.org" -t versus-online:0.5.0 server
```

`PIP_TRUSTED_HOSTS` jest tylko dla lokalnego Avast/MITM. Na VPS buduj bez tego argumentu.

## Sprawdzenie

```powershell
ssh @sshArgs "docker inspect --format '{{.State.Health.Status}}' versus; docker logs versus --tail 30"
```

Publicznie:

```powershell
curl.exe -fsS https://dremauslab.pl/versus/ready
```

Oczekiwane: `status=ok`, `provider=nvidia`, `configured=true`, role modeli.

## Parowanie

```powershell
# jeden kod, 10 minut
ssh @sshArgs "docker exec versus python -m app.security.pairing new"

# 10 kodów dla testerów, ważne 24 h
ssh @sshArgs "docker exec -e EDGE_PAIRING_TTL_S=86400 versus python -m app.security.pairing new 10"
```

Kod jest jednorazowy; `new N` tworzy 1–50 kodów, a `EDGE_PAIRING_TTL_S`
(60 s – 7 dni) wydłuża TTL. Tokeny są w `/opt/versus/data/tokens.json`
(w kontenerze `/data/tokens.json`), kody (hash) w `pairing.json`.

## GitHub

`versus.env` zawiera `GITHUB_TOKEN` i `GITHUB_USER=Dremaus`. Endpointy:

- `GET /v1/github/status`
- `GET /v1/github/repos?limit=50`
- `GET /v1/github/repos/{owner}/{repo}/tree?path=&ref=`
- `GET /v1/github/repos/{owner}/{repo}/file?path=&ref=`

Kod jest read-only: brak commitów, issue, ustawień i usuwania. Token nie jest
logowany. Dla produkcji zalecany fine-grained PAT z `Contents: read` i
`Metadata: read` tylko dla wybranych repozytoriów; obecny token `gho_` ma szerszy
scope i powinien zostać zastąpiony.

## Caddy

Trasa jest w `/opt/fleet/compose/Caddyfile.dremauslab`:

```caddyfile
@versusRoot path /versus
redir @versusRoot /versus/ 302

@versusPath path /versus/*
handle @versusPath {
    handle_path /versus/* {
        reverse_proxy versus:8088 {
            flush_interval -1
        }
    }
}
```

Zmiana przez `caddy-update.sh` tworzy backup i robi rollback, jeśli Caddy nie
wstanie zdrowy. Ostatni backup: `/opt/fleet/backups/caddy-*`.

## Logi i diagnostyka

```powershell
ssh @sshArgs "docker logs versus --tail 100"
ssh @sshArgs "docker exec fleet-caddy wget -qO- http://versus:8088/health"
ssh @sshArgs "docker exec versus python -c 'import urllib.request; print(urllib.request.urlopen(chr(104)+chr(116)+chr(116)+chr(112)+chr(58)+chr(47)+chr(47)+chr(49)+chr(50)+chr(55)+chr(46)+chr(48)+chr(46)+chr(48)+chr(46)+chr(49)+chr(58)+chr(56)+chr(48)+chr(56)+chr(56)+chr(47)+chr(114)+chr(101)+chr(97)+chr(100)+chr(121)).read().decode())'"
```

## Rollback

```powershell
ssh @sshArgs "cd /opt/versus && sudo docker compose down"
```

Caddy: uruchom `sudo bash /opt/fleet/backups/caddy-<czas>/rollback.sh`.
Dane pozostają w `/opt/versus/data`; przed zmianami zrób kopię:

```powershell
ssh @sshArgs "sudo tar czf /var/backups/versus-$(date +%F).tgz -C /opt/versus data"
```

## Czego nie zmieniano

- DNS, Cloudflare Tunnel ingress, router, VPS.
- Istniejące aplikacje `fleet-*` i ich kontenery.
- Porty 80/443; Caddy nadal jedynym wejściem HTTP.
