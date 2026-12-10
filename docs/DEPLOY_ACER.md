# Wdrożenie Versus na Acerze z GHCR

Obraz produkcyjny Versus jest budowany w GitHub Actions
(`.github/workflows/versus-image.yml`). Push do `main` i pull request tylko
budują obraz i uruchamiają smoke test; **nie publikują**. Publikacja odbywa się
wyłącznie ręcznie przez `workflow_dispatch` z `publish: true`, z gałęzi `main`.

Workflow publikuje:

- `:<sha7>` — niezmienny tag dla konkretnego commita, np. `:a1b2c3d`;
- `:main` — ostatni opublikowany obraz z `main`.

`ci.yml` pozostaje bez zmian.

Smoke test workflow sprawdza:

- kontener osiąga `healthy`,
- `GET /health` zwraca 200 i `status=ok`,
- `GET /demo/` zwraca 200,
- `POST /v1/demo/chat` bez flagi zwraca 404.

## Publikowanie obrazu (właściciel)

Workflow nie publikuje przy zwykłym pushu ani na PR. Aby opublikować obraz:

1. GitHub → **Actions** → **Versus image** → **Run workflow**.
2. Wybierz gałąź **main**.
3. Ustaw `publish: true`.
4. Pierwsza publikacja: ustaw także `first_publish_ack: true`. Workflow przed
   `docker push` sprawdza przez API widoczność istniejącego pakietu
   `versus-online`; przy braku pakietu bez tej zgody przerywa, a przy pakiecie
   innym niż `private` przerywa zawsze.
5. Po pierwszej publikacji **od razu** sprawdź GitHub → **Packages** →
   **versus-online** → **Package settings**, czy widoczność to **Private**.
   Jeśli nie, ustaw Private. Dopiero potem rób `docker pull` na Acerze.
6. Kolejne publikacje: `publish: true`, `first_publish_ack: false`.

Workflow nie zmienia widoczności pakietu. `first_publish_ack` dotyczy tylko
pierwszego utworzenia pakietu; nie omija sprawdzenia `visibility=private` dla
istniejącego pakietu. `workflow_dispatch` z `publish: true` z innej gałęzi niż
`main` kończy się błędem przed push.

## Logowanie do prywatnego pakietu

Pakiet pozostaje prywatny. Na Acerze zaloguj się kontem właściciela lub tokenem
z zakresem `read:packages`:

```bash
docker login ghcr.io -u Dremaus
```

Nie zapisuj tokenu w repo, compose ani historii poleceń.

## Wdrożenie tagu

`<sha7>` odczytaj z podsumowania workflow **Versus image** albo z tagu obrazu.

```bash
TAG=<sha7>
cd /opt/versus
sudo cp -p docker-compose.yml docker-compose.yml.bak
docker pull ghcr.io/dremaus/versus-online:"$TAG"
sudo sed -i "s|image: .*versus-online.*|image: ghcr.io/dremaus/versus-online:$TAG|" docker-compose.yml
sudo docker compose -f /opt/versus/docker-compose.yml up -d
```

Nie używaj `--build`: to uruchamia lokalny build, który na Dockerze 29.1.3 z
containerd snapshotterem może paść na `HEALTHCHECK` z błędem
`failed to commit: lease does not exist`.

## Healthcheck po wdrożeniu

```bash
for i in $(seq 1 18); do
  state=$(sudo docker inspect --format '{{.State.Health.Status}}' versus 2>/dev/null || true)
  [ "$state" = "healthy" ] && break
  sleep 5
done
echo "health=$state"
sudo docker logs versus --tail 30
curl -fsS http://127.0.0.1:8088/health
curl -fsS https://dremauslab.pl/versus/health
```

Oczekiwane: `healthy`, `{"status":"ok"}`, brak błędów startu w logach.

## Rollback

Wróć do poprzedniego tagu `:<sha7>`, nie do ruchomego `:main`:

```bash
PREV=<poprzedni-sha7>
cd /opt/versus
docker pull ghcr.io/dremaus/versus-online:"$PREV"
sudo sed -i "s|image: .*versus-online.*|image: ghcr.io/dremaus/versus-online:$PREV|" docker-compose.yml
sudo docker compose -f /opt/versus/docker-compose.yml up -d
sudo docker inspect --format '{{.State.Health.Status}}' versus
```

Poprzedni obraz zostaje lokalnie, więc rollback nie wymaga ponownego builda.
Jeśli compose był kopiowany, można też przywrócić `docker-compose.yml.bak`.

## Lokalny build awaryjny

Tylko gdy GHCR lub workflow jest niedostępny:

```bash
cd /opt/versus
sudo docker build -t versus-online:local server
sudo sed -i "s|image: .*versus-online.*|image: versus-online:local|" docker-compose.yml
sudo docker compose -f /opt/versus/docker-compose.yml up -d
```

To jest ścieżka awaryjna. Preferowany jest obraz `:<sha7>` z GHCR, bo powstał
w CI z tym samym `server/Dockerfile`, przeszedł smoke test i ma etykiety OCI
`source` i `revision`.
