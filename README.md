# Versus

Asystent AI w dwóch trybach:

- **lokalny** — Ollama na małym urządzeniu; dane nie opuszczają domu ani firmy,
- **online** — NVIDIA NIM przez API zgodne z OpenAI; szybciej i mocniej, ale treść
  rozmowy jest wysyłana do dostawcy modeli.

Tryb online działa na serwerze **Acer** i jest dostępny pod
**https://dremauslab.pl/versus/**. Versus ma też read-only przeglądarkę
repozytoriów GitHub (`docs/ACER.md`, `docs/ONLINE.md`).

![Czat Versus z wyborem modelu](docs/assets/versus-chat.jpg)

Przeglądarka repozytoriów GitHub (tylko odczyt, z tokenem lub publicznie):

![Repozytoria GitHub w Versus](docs/assets/versus-github.jpg)

Pełny plan projektu (cele, sprzęt, modele, architektura, koszty, roadmapa) jest w dokumencie projektowym: https://claude.ai/artifact/WgErVzXtiF86DtRptPqoMX

## Struktura repozytorium

| Katalog | Zawartość |
| --- | --- |
| `server/` | Serwer API (FastAPI) z orkiestratorem LangGraph: router modeli, API zgodne z OpenAI, strumieniowanie SSE, uwierzytelnianie, interfejs webowy |
| `server/app/web/` | Ciemny interfejs PWA: parowanie, czat, historia, wybór modelu |
| `mobile/android-native/` | Natywny wrapper APK (Java + WebView) dla trybu online |
| `deploy/` | Docker Compose + Caddy dla VPS i Acera (`deploy/acer/`) |
| `deploy/acer/` | compose, env i snippet Caddy dla `/versus/` |
| `mobile/app/` | Starszy klient Flutter: kreator, parowanie QR, czat, pliki, głos |
| `device/` | Instalacja urządzenia: skrypt instalacyjny, katalog modeli z Hugging Face, usługa systemd |
| `docs/` | API (`api.md`), online (`ONLINE.md`), Acer (`ACER.md`), wdrożenie (`DEPLOY.md`), runbook (`RUNBOOK.md`), QA (`QA_ONLINE.md`), bezpieczeństwo (`security.md`), decyzje (`decisions.md`), plan prac (`roadmap.md`), integracje z aplikacjami (`INTEGRACJE.md`) |
| `eval/`, `tools/` | Zestaw 100 pytań PL/EN i benchmark na tydzień testów |

## Tryby pracy

| | Lokalny | Online |
| --- | --- | --- |
| Model | Ollama, GGUF | NVIDIA NIM |
| Prywatność | dane zostają na urządzeniu | treść trafia do NVIDIA |
| Sprzęt | mini PC / laptop | dowolny serwer z HTTPS |
| Start | `device/install.sh` | Acer + Cloudflare Tunnel (`docs/ACER.md`) |
| Klient | Flutter / API | PWA + APK WebView |
| Router | Qwen 0.8B | Nemotron Bolt E4B |

## Założenia lokalne (stan na 31.10.2026)

- **Modele:** gotowe, otwarte wagi z Hugging Face w formacie GGUF, uruchamiane przez Ollamę.
  - Model główny: Qwen3.5-4B (polski i angielski, obrazy).
  - Router i proste czynności: Qwen3.5-0.8B.
  - Model kodu: Granite 4.2 8B (faza 5).
  - Bielik-4.5B-v3.0-Instruct: preinstalowany, do włączenia w ustawieniach.
- **Orkiestracja:** LangGraph; router w MVP to reguły + klasyfikacja małym modelem.
- **Zdalny dostęp:** Tailscale na start, później własny serwer przekaźnikowy.
- **Sprzęt:** mini PC z AMD Ryzen AI (zalecane 32 GB DDR5 w dwóch modułach), Ubuntu 24.04, Ollama na zintegrowanym Radeonie przez Vulkan. Szczegóły: [docs/hardware.md](docs/hardware.md).

## Szybki start online (NVIDIA NIM)

```powershell
cd server
$env:NVIDIA_API_KEY = (Get-Content "$env:USERPROFILE\API nvidia.txt" -Raw).Trim()
.\run-online.ps1 -Port 8088 -Tunnel
```

Serwer wystawia się lokalnie pod `http://127.0.0.1:8088/`, a publicznie pod
**https://dremauslab.pl/versus/**. APK jest w
`mobile/android-native/app/build/outputs/apk/release/` oraz w
[wydaniu v0.5.0](https://github.com/Dremaus/Versus/releases/tag/v0.5.0). Pełna
instrukcja: [docs/ONLINE.md](docs/ONLINE.md), Acer: [docs/ACER.md](docs/ACER.md),
procedury ops: [docs/RUNBOOK.md](docs/RUNBOOK.md). APK obsługuje obrazy,
dokumenty TXT/PDF/XLSX, mikrofon i przeglądarkę GitHub.

## Szybki start lokalny (serwer, tryb deweloperski)

Wymagania: Python 3.10+, działająca Ollama (`http://localhost:11434`).

```bash
cd server
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

export EDGE_TOKENS_FILE="$PWD/.tokens.json"
python -m app.security.tokens add "Mój laptop"   # token trafi do pliku 0600
CLI zapisuje token do nowego pliku z uprawnieniami 0600 (domyślnie `token-<id>.txt` obok pliku tokenów) i pokazuje tylko ścieżkę. Opcjonalnie wskaż plik przez `--out <ścieżka>`. Po przekazaniu tokenu operator usuwa plik.

export EDGE_DB_FILE="$PWD/.edge.db" EDGE_PAIRING_FILE="$PWD/.pairing.json"
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8080
```

Test:

```bash
curl -N http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","stream":true,"messages":[{"role":"user","content":"Cześć! Kim jesteś?"}]}'
```

Model `auto` włącza router: serwer sam wybiera model do zadania. Można też podać nazwę konkretnego modelu z katalogu.

Testy: `cd server && pytest`.

## Repozytoria GitHub tylko dla właściciela

Domyślnie **żadne** urządzenie nie ma dostępu do repozytoriów. Zakres `repos`
nadaje się wyłącznie z CLI na serwerze (na Acerze kontener nazywa się `versus`):

```bash
docker exec -it versus python -m app.security.tokens list
docker exec -it versus python -m app.security.tokens grant <device-id> repos
docker exec -it versus python -m app.security.tokens revoke-scope <device-id> repos
```

`list` pokazuje id, nazwę, rodzaj, zakresy i datę — nigdy hash ani token.
Nowy telefon właściciela można sparować od razu z dostępem:

```bash
docker exec -it versus python -m app.security.pairing new --repos
```

Bez zakresu każde `/v1/github/*` zwraca `403` z kodem `repos_forbidden`,
a UI nie pokazuje przycisku „Repozytoria” (status nie ujawnia nazwy użytkownika
GitHub). Tokeny usługowe nadal nie mają dostępu. Stary `tokens.json` bez pola
`scopes` wczytuje się jako pusta lista — rollback to `git revert` commita;
istniejące urządzenia działają dalej bez repozytoriów.

## Instalacja na urządzeniu

```bash
sudo device/install.sh
```

Skrypt instaluje Ollamę, pobiera modele z `device/models.yaml` i uruchamia serwer jako usługę systemd. Szczegóły w `device/README.md`.

## Bezpieczeństwo

W trybie lokalnym urządzenie nie ma portów dostępnych z internetu: serwer i Ollama
nasłuchują tylko na `127.0.0.1`, a telefon łączy się przez szyfrowany tunel Tailscale.
W trybie online publiczny jest wyłącznie interfejs FastAPI, nadal bez bezpośredniego
portu do modeli. Każdy telefon ma własny, unieważnialny token; klucz NVIDIA zostaje
na serwerze. Model zagrożeń i pełna lista zabezpieczeń: [docs/security.md](docs/security.md).
Zgłaszanie podatności: [SECURITY.md](SECURITY.md).

## Licencja

[Apache License 2.0](LICENSE).
