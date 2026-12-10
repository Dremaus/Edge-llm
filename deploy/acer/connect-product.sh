#!/usr/bin/env bash
# Podłącza jeden produkt do Versus na Acerze.
#
# Uruchamia właściciel na hoście. Domyślnie tylko pokazuje plan (--dry-run).
# --apply tworzy kopię profilu i env, dopisuje profil, tworzy token usługowy
#         (scope chat) i zapisuje go wyłącznie do env produktu.
# --rollback przywraca kopię i unieważnia token utworzony przez ten skrypt.
#
# Token nie jest nigdy wypisywany na stdout/stderr ani do logów.
#
# Zmienne BACKUP_*, PROFILES_EXISTED, ENV_EXISTED i TOKEN_ID pochodzą ze pliku
# stanu zapisanego przez ten skrypt. Shellcheck nie widzi przypisań w pliku,
# który jest źródłowany, więc wyłączamy tylko tę kontrolę.
# shellcheck disable=SC2153

set -euo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="${VERSUS_DATA_DIR:-/opt/versus/data}"
PROFILES_FILE="${VERSUS_PROFILES_FILE:-$DATA_DIR/app-profiles.json}"
PROFILES_SOURCE="${VERSUS_PRODUCT_PROFILES:-$SCRIPT_DIR/app-profiles.products.json}"
COMPOSE_DIR="${FLEET_COMPOSE_DIR:-/opt/fleet/compose}"
BACKUP_ROOT="${VERSUS_BACKUP_DIR:-/opt/fleet/backups/product-connect}"
STATE_ROOT="${VERSUS_STATE_DIR:-/opt/fleet/state/product-connect}"
VERSUS_CONTAINER="${VERSUS_CONTAINER:-versus}"
VERSUS_URL="${VERSUS_URL:-http://versus:8088}"
DOCKER_BIN="${DOCKER_BIN:-docker}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

usage() {
  cat >&2 <<'EOF'
Użycie: connect-product.sh <aplikacja> [--dry-run|--apply|--rollback]

Aplikacje: signalsend, osk, serwispro, eskarbonka, epapug, osiedle, fleettech
Domyślnie: --dry-run. --apply zmienia pliki i restartuje tylko ten produkt.
EOF
}

die() {
  printf 'BŁĄD: %s\n' "$*" >&2
  exit 1
}

app_name() {
  case "$1" in
    signalsend) printf 'SignalSend' ;;
    osk) printf 'OSK Control' ;;
    serwispro) printf 'SerwisPro' ;;
    eskarbonka) printf 'eSkarbonka' ;;
    epapug) printf 'ePapug' ;;
    osiedle) printf 'Osiedle Admin' ;;
    fleettech) printf 'Fleet Tech' ;;
    *) die "nieznana aplikacja: $1" ;;
  esac
}

env_url_key() {
  case "$1" in
    signalsend) printf 'VERSUS_URL' ;;
    osk) printf 'OSK_VERSUS_URL' ;;
    serwispro) printf 'SERWISPRO_VERSUS_URL' ;;
    eskarbonka) printf 'ESKARBONKA_VERSUS_URL' ;;
    epapug) printf 'EPAPUG_VERSUS_URL' ;;
    osiedle) printf 'OSIEDLE_VERSUS_URL' ;;
    fleettech) printf 'FLEETTECH_VERSUS_URL' ;;
    *) die "brak mapy URL dla $1" ;;
  esac
}

env_token_key() {
  case "$1" in
    signalsend) printf 'VERSUS_TOKEN' ;;
    osk) printf 'OSK_VERSUS_TOKEN' ;;
    serwispro) printf 'SERWISPRO_VERSUS_TOKEN' ;;
    eskarbonka) printf 'ESKARBONKA_VERSUS_TOKEN' ;;
    epapug) printf 'EPAPUG_VERSUS_TOKEN' ;;
    osiedle) printf 'OSIEDLE_VERSUS_TOKEN' ;;
    fleettech) printf 'FLEETTECH_VERSUS_TOKEN' ;;
    *) die "brak mapy tokenu dla $1" ;;
  esac
}

service_name() {
  case "$1" in
    osiedle) printf 'osiedle-admin' ;;
    fleettech) printf 'fleet-tech' ;;
    *) printf '%s' "$1" ;;
  esac
}

env_file_for() {
  printf '%s/%s.env' "$COMPOSE_DIR" "$1"
}

compose_file_for() {
  printf '%s/%s.yml' "$COMPOSE_DIR" "$1"
}

state_file_for() {
  printf '%s/%s.state' "$STATE_ROOT" "$1"
}

backup_dir_for() {
  printf '%s/%s' "$BACKUP_ROOT" "$1"
}

read_env_value() {
  local file="$1" key="$2"
  [ -f "$file" ] || return 0
  sed -n "/^${key}=/{s/^${key}=//p;q;}" "$file" | tr -d '"' | tr -d "'"
}

ensure_source_profile() {
  [ -f "$PROFILES_SOURCE" ] || die "brak $PROFILES_SOURCE"
  "$PYTHON_BIN" - "$PROFILES_SOURCE" "$APP" <<'PY'
import json
import sys

path, app = sys.argv[1], sys.argv[2]
try:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
except (OSError, ValueError) as exc:
    raise SystemExit(f"nie można odczytać profili: {exc}")
apps = data.get("apps")
if not isinstance(apps, dict) or app not in apps:
    raise SystemExit(f"brak profilu {app} w {path}")
PY
}

merge_profile() {
  "$PYTHON_BIN" - "$PROFILES_FILE" "$PROFILES_SOURCE" "$APP" <<'PY'
import json
import os
import sys
import tempfile

profiles_file, source_file, app = sys.argv[1], sys.argv[2], sys.argv[3]
with open(source_file, encoding="utf-8") as handle:
    source = json.load(handle)
profile = source["apps"][app]
data = {"apps": {}}
if os.path.exists(profiles_file):
    with open(profiles_file, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise SystemExit("app-profiles.json musi być obiektem")
    if not isinstance(data.get("apps"), dict):
        data["apps"] = {}
data["apps"][app] = profile
parent = os.path.dirname(profiles_file) or "."
os.makedirs(parent, exist_ok=True)
fd, temp = tempfile.mkstemp(dir=parent, prefix=".app-profiles-")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(temp, 0o644)
    os.replace(temp, profiles_file)
except BaseException:
    try:
        os.unlink(temp)
    except OSError:
        pass
    raise
PY
}

write_env_values() {
  local file="$1" url_key="$2" url="$3" token_key="$4" token_file="$5"
  "$PYTHON_BIN" - "$file" "$url_key" "$url" "$token_key" "$token_file" <<'PY'
import os
import sys
import tempfile

path, url_key, url, token_key, token_file = sys.argv[1:6]
with open(token_file, encoding="utf-8") as handle:
    token = handle.read().strip()
if not token:
    raise SystemExit("pusty token")

lines = []
if os.path.exists(path):
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()

def replace(lines, key, value):
    prefix = f"{key}="
    out = []
    replaced = False
    for line in lines:
        if line.startswith(prefix):
            out.append(f"{key}={value}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{key}={value}")
    return out

lines = replace(lines, url_key, url)
lines = replace(lines, token_key, token)
parent = os.path.dirname(path) or "."
os.makedirs(parent, exist_ok=True)
fd, temp = tempfile.mkstemp(dir=parent, prefix=".versus-env-")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines).rstrip() + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(temp, 0o600)
    os.replace(temp, path)
finally:
    try:
        os.unlink(temp)
    except OSError:
        pass
PY
}

create_token() {
  local token_file
  token_file="$(mktemp)"
  if ! "$DOCKER_BIN" exec "$VERSUS_CONTAINER" sh -c '
    set -eu
    out="$(mktemp -u /tmp/versus-token-XXXXXX)"
    log="$(mktemp)"
    python -m app.security.tokens add-service "$1" "$2" --scopes chat --out "$out" >"$log"
    id="$(sed -n "s/^id: //p" "$log" | head -n 1)"
    token="$(cat "$out")"
    rm -f "$out" "$log"
    printf "%s\n%s\n" "$id" "$token"
  ' sh "$APP" "$(app_name "$APP")" >"$token_file"; then
    rm -f "$token_file"
    die "nie udało się utworzyć tokenu (szczegóły w logu kontenera)"
  fi
  TOKEN_ID="$(sed -n '1p' "$token_file")"
  TOKEN_VALUE="$(sed -n '2p' "$token_file")"
  rm -f "$token_file"
  case "$TOKEN_VALUE" in
    vs_*) ;;
    *) die "CLI nie zwróciło tokenu usługowego" ;;
  esac
}

restart_product() {
  local compose_file env_file
  compose_file="$(compose_file_for "$APP")"
  env_file="$(env_file_for "$APP")"
  [ -f "$compose_file" ] || die "brak pliku compose: $compose_file"
  if [ -f "$env_file" ]; then
    "$DOCKER_BIN" compose --env-file "$env_file" -f "$compose_file" up -d "$(service_name "$APP")" >/dev/null
  else
    "$DOCKER_BIN" compose -f "$compose_file" up -d "$(service_name "$APP")" >/dev/null
  fi
}

product_health() {
  local state
  state="$("$DOCKER_BIN" inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$(service_name "$APP")" 2>/dev/null || true)"
  case "$state" in
    healthy|running) return 0 ;;
    *) printf 'product health: %s\n' "${state:-brak kontenera}" >&2; return 1 ;;
  esac
}

versus_probe() {
  local output
  output="$(mktemp)"
  # Zapytanie idzie z wnętrza kontenera Versus: nazwa `versus` nie rozwiązuje
  # się na hoście. Token wchodzi przez stdin, nie przez argv ani log.
  if ! printf '%s\n' "$TOKEN_VALUE" | "$DOCKER_BIN" exec -i "$VERSUS_CONTAINER" python -c '
import json
import sys
import urllib.error
import urllib.request

token = sys.stdin.readline().strip()
if not token.startswith("vs_"):
    raise SystemExit("brak tokenu")
base = "http://127.0.0.1:8088"

def call(path, payload=None):
    data = None
    headers = {"Authorization": "Bearer " + token}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(base + path, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.status, response.read().decode("utf-8", "replace")

try:
    status, _ = call("/v1/models")
    if status != 200:
        raise SystemExit("models")
    status, body = call(
        "/v1/chat/completions",
        {
            "model": "auto",
            "save": False,
            "stream": False,
            "messages": [{"role": "user", "content": "Odpowiedz jednym slowem: OK"}],
        },
    )
    if status != 200 or "content" not in body:
        raise SystemExit("chat")
except (urllib.error.URLError, OSError, ValueError) as exc:
    raise SystemExit(str(exc))
print("OK")
' >"$output" 2>&1; then
    rm -f "$output"
    printf 'assistant status/query: FAIL\n' >&2
    return 1
  fi
  rm -f "$output"
  return 0
}

show_plan() {
  printf 'APP=%s\n' "$APP"
  printf 'profile: %s -> %s\n' "$PROFILES_SOURCE" "$PROFILES_FILE"
  printf 'env: %s\n' "$(env_file_for "$APP")"
  printf '%s=%s\n' "$(env_url_key "$APP")" "$VERSUS_URL"
  printf '%s=***\n' "$(env_token_key "$APP")"
  printf 'compose: %s (service %s)\n' "$(compose_file_for "$APP")" "$(service_name "$APP")"
}

do_apply() {
  local env_file backup_dir state_file profiles_existed env_existed token token_file
  env_file="$(env_file_for "$APP")"
  backup_dir="$(backup_dir_for "$APP")"
  state_file="$(state_file_for "$APP")"

  ensure_source_profile
  mkdir -p "$BACKUP_ROOT" "$STATE_ROOT"
  chmod 700 "$BACKUP_ROOT" "$STATE_ROOT"

  if [ -f "$state_file" ]; then
    # Idempotentny re-run: nie nadpisujemy pierwszej kopii.
    # shellcheck disable=SC1090
    . "$state_file"
    backup_dir="$BACKUP_DIR"
    if [ ! -f "$BACKUP_PROFILES" ] && [ "$PROFILES_EXISTED" = "1" ]; then
      die "brak kopii profili z poprzedniego --apply: $BACKUP_PROFILES"
    fi
    if [ "$ENV_EXISTED" = "1" ] && [ ! -f "$BACKUP_ENV" ]; then
      die "brak kopii env z poprzedniego --apply: $BACKUP_ENV"
    fi
  else
    mkdir -p "$backup_dir"
    chmod 700 "$backup_dir"
    profiles_existed=0
    if [ -f "$PROFILES_FILE" ]; then
      profiles_existed=1
      cp -p "$PROFILES_FILE" "$backup_dir/app-profiles.json"
      chmod 600 "$backup_dir/app-profiles.json"
    fi
    env_existed=0
    if [ -f "$env_file" ]; then
      env_existed=1
      cp -p "$env_file" "$backup_dir/product.env"
      chmod 600 "$backup_dir/product.env"
    fi
    {
      printf 'APP=%q\n' "$APP"
      printf 'BACKUP_DIR=%q\n' "$backup_dir"
      printf 'PROFILES_EXISTED=%s\n' "$profiles_existed"
      printf 'ENV_EXISTED=%s\n' "$env_existed"
      printf 'BACKUP_PROFILES=%q\n' "$backup_dir/app-profiles.json"
      printf 'BACKUP_ENV=%q\n' "$backup_dir/product.env"
      printf 'TOKEN_ID=%q\n' ''
    } >"$state_file"
    chmod 600 "$state_file"
  fi

  merge_profile

  token="$(read_env_value "$env_file" "$(env_token_key "$APP")")"
  if [ -z "$token" ]; then
    if [ -n "${TOKEN_ID:-}" ]; then
      # Poprzedni token zniknął z env: unieważnij go, zanim powstanie nowy.
      if ! "$DOCKER_BIN" exec "$VERSUS_CONTAINER" python -m app.security.tokens revoke "$TOKEN_ID" >/dev/null 2>&1; then
        printf 'UWAGA: nie udało się unieważnić poprzedniego tokenu %s\n' "$TOKEN_ID" >&2
      fi
      TOKEN_ID=""
    fi
    create_token
    token="$TOKEN_VALUE"
    # Zapisz id do rollbacku bez wypisywania tokenu.
    if grep -q '^TOKEN_ID=' "$state_file"; then
      sed -i "s/^TOKEN_ID=.*/TOKEN_ID=${TOKEN_ID}/" "$state_file"
    else
      printf 'TOKEN_ID=%s\n' "$TOKEN_ID" >>"$state_file"
    fi
    chmod 600 "$state_file"
  else
    TOKEN_VALUE="$token"
    TOKEN_ID="$(sed -n '/^TOKEN_ID=/{s/^TOKEN_ID=//p;q;}' "$state_file")"
  fi

  token_file="$(mktemp)"
  printf '%s\n' "$token" >"$token_file"
  write_env_values "$env_file" "$(env_url_key "$APP")" "$VERSUS_URL" "$(env_token_key "$APP")" "$token_file"
  rm -f "$token_file"
  chmod 600 "$env_file"

  restart_product
  if ! product_health; then
    printf 'PRODUCT %s: FAIL (health)\n' "$APP" >&2
    return 1
  fi
  if ! versus_probe; then
    printf 'PRODUCT %s: FAIL (assistant)\n' "$APP" >&2
    return 1
  fi
  printf 'PRODUCT %s: OK\n' "$APP"
}

do_rollback() {
  local state_file env_file revoke_failed
  state_file="$(state_file_for "$APP")"
  env_file="$(env_file_for "$APP")"
  revoke_failed=0
  [ -f "$state_file" ] || die "brak stanu rollbacku dla $APP"
  # shellcheck disable=SC1090
  . "$state_file"
  if [ "$PROFILES_EXISTED" = "1" ]; then
    [ -f "$BACKUP_PROFILES" ] || die "brak kopii profili: $BACKUP_PROFILES"
    cp -p "$BACKUP_PROFILES" "$PROFILES_FILE"
  else
    rm -f "$PROFILES_FILE"
  fi
  if [ "$ENV_EXISTED" = "1" ]; then
    [ -f "$BACKUP_ENV" ] || die "brak kopii env: $BACKUP_ENV"
    cp -p "$BACKUP_ENV" "$env_file"
    chmod 600 "$env_file"
  else
    rm -f "$env_file"
  fi
  if [ -n "${TOKEN_ID:-}" ]; then
    if ! "$DOCKER_BIN" exec "$VERSUS_CONTAINER" python -m app.security.tokens revoke "$TOKEN_ID" >/dev/null; then
      revoke_failed=1
    fi
  fi
  restart_product
  if [ "$revoke_failed" = "1" ]; then
    printf 'PRODUCT %s: ROLLBACK plików OK, ale token %s nadal ważny. Stan zachowany; popraw i uruchom --rollback ponownie.\n' "$APP" "$TOKEN_ID" >&2
    return 1
  fi
  rm -f "$state_file"
  printf 'PRODUCT %s: ROLLBACK OK\n' "$APP"
}

main() {
  APP="${1:-}"
  [ -n "$APP" ] || { usage; exit 2; }
  case "$APP" in
    signalsend|osk|serwispro|eskarbonka|epapug|osiedle|fleettech) ;;
    *) usage; die "nieznana aplikacja: $APP" ;;
  esac
  local action="${2:---dry-run}"
  case "$action" in
    --dry-run)
      ensure_source_profile
      show_plan
      printf 'DRY-RUN: nic nie zmieniono\n'
      ;;
    --apply)
      show_plan
      do_apply
      ;;
    --rollback)
      do_rollback
      ;;
    *)
      usage
      die "nieznana akcja: $action"
      ;;
  esac
}

main "$@"
