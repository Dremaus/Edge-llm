#!/usr/bin/env bash
# Podłącza jeden produkt z Acera do Versus.
#
# Uruchamia właściciel na hoście. Domyślnie tylko pokazuje plan (--dry-run).
# --apply tworzy kopię profili, env i compose Versus, dopisuje profil, tworzy
#         token usługowy (scope chat) i zapisuje go wyłącznie do env produktu.
# --rollback przywraca kopie i unieważnia token utworzony przez ten skrypt.
#
# Token nie jest nigdy wypisywany na stdout/stderr ani do logów.
#
# Układ Acera:
#   /opt/fleet/compose/docker-compose.yml  (projekt fleet-home, wszystkie usługi)
#   /opt/fleet/compose/<aplikacja>.env     (env_file w compose)
#   /opt/versus/docker-compose.yml         (compose Versus, poza repo)
#   /opt/versus/data/app-profiles.json     (montowane jako /data)
#
# Zmienne BACKUP_*, PROFILES_EXISTED, ENV_EXISTED, VERSUS_COMPOSE_* i TOKEN_ID
# pochodzą ze pliku stanu zapisanego przez ten skrypt. Shellcheck nie widzi
# przypisań w pliku, który jest źródłowany, więc wyłączamy tylko tę kontrolę.
# shellcheck disable=SC2153

set -euo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
FLEET_COMPOSE_FILE="${FLEET_COMPOSE_FILE:-/opt/fleet/compose/docker-compose.yml}"
FLEET_COMPOSE_DIR="$(dirname -- "$FLEET_COMPOSE_FILE")"
FLEET_PROJECT="${FLEET_PROJECT:-fleet-home}"
VERSUS_COMPOSE="${VERSUS_COMPOSE_FILE:-/opt/versus/docker-compose.yml}"
VERSUS_DATA_DIR="${VERSUS_DATA_DIR:-/opt/versus/data}"
PROFILES_FILE="${VERSUS_PROFILES_FILE:-$VERSUS_DATA_DIR/app-profiles.json}"
PROFILES_SOURCE="${VERSUS_PRODUCT_PROFILES:-$SCRIPT_DIR/app-profiles.products.json}"
VERSUS_CONTAINER="${VERSUS_CONTAINER:-versus}"
VERSUS_PROFILES_CONTAINER_PATH="${VERSUS_PROFILES_CONTAINER_PATH:-/data/app-profiles.json}"
VERSUS_URL="${VERSUS_URL:-http://versus:8088}"
VERSUS_PROFILES_UID="${VERSUS_PROFILES_UID:-10001}"
VERSUS_PROFILES_GID="${VERSUS_PROFILES_GID:-10001}"
BACKUP_ROOT="${VERSUS_BACKUP_DIR:-/opt/fleet/backups/product-connect}"
STATE_ROOT="${VERSUS_STATE_DIR:-/opt/fleet/state/product-connect}"
DOCKER_BIN="${DOCKER_BIN:-docker}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

APPS=(signalsend signalsend-demo osk serwispro eskarbonka epapug osiedle)

usage() {
  cat >&2 <<'EOF'
Użycie: connect-product.sh --check-all
        connect-product.sh <aplikacja> [--dry-run|--apply|--rollback]

Aplikacje: signalsend, signalsend-demo, osk, serwispro, eskarbonka, epapug, osiedle
Domyślnie: --dry-run. --apply zmienia pliki i restartuje tylko ten produkt.
--check-all: tylko odczyt stanu wszystkich aplikacji.
Fleet Tech nie działa na Acerze; ten skrypt go nie obsługuje.
EOF
}

die() {
  printf 'BŁĄD: %s\n' "$*" >&2
  exit 1
}

app_name() {
  case "$1" in
    signalsend) printf 'SignalSend' ;;
    signalsend-demo) printf 'SignalSend demo' ;;
    osk) printf 'OSK Control' ;;
    serwispro) printf 'SerwisPro' ;;
    eskarbonka) printf 'eSkarbonka' ;;
    epapug) printf 'ePapug' ;;
    osiedle) printf 'Osiedle Admin' ;;
    *) die "nieznana aplikacja: $1" ;;
  esac
}

service_name() {
  case "$1" in
    signalsend) printf 'signalsend' ;;
    signalsend-demo) printf 'signalsend-demo' ;;
    osk) printf 'osk-control' ;;
    serwispro) printf 'serwispro' ;;
    eskarbonka) printf 'eskarbonka' ;;
    epapug) printf 'epapug' ;;
    osiedle) printf 'osiedle-demo' ;;
    *) die "brak usługi compose dla $1" ;;
  esac
}

env_file_for() {
  case "$1" in
    signalsend) printf '%s/signalsend.env' "$FLEET_COMPOSE_DIR" ;;
    signalsend-demo) printf '%s/signalsend-demo.env' "$FLEET_COMPOSE_DIR" ;;
    osk) printf '%s/osk.env' "$FLEET_COMPOSE_DIR" ;;
    serwispro) printf '%s/serwispro.env' "$FLEET_COMPOSE_DIR" ;;
    eskarbonka) printf '%s/eskarbonka.env' "$FLEET_COMPOSE_DIR" ;;
    epapug) printf '%s/epapug.env' "$FLEET_COMPOSE_DIR" ;;
    osiedle) printf '%s/osiedle-demo.env' "$FLEET_COMPOSE_DIR" ;;
    *) die "brak pliku env dla $1" ;;
  esac
}

env_url_key() {
  case "$1" in
    signalsend|signalsend-demo) printf 'VERSUS_URL' ;;
    osk) printf 'OSK_VERSUS_URL' ;;
    serwispro) printf 'SERWISPRO_VERSUS_URL' ;;
    eskarbonka) printf 'ESKARBONKA_VERSUS_URL' ;;
    epapug) printf 'EPAPUG_VERSUS_URL' ;;
    osiedle) printf 'OSIEDLE_VERSUS_URL' ;;
    *) die "brak mapy URL dla $1" ;;
  esac
}

env_token_key() {
  case "$1" in
    signalsend|signalsend-demo) printf 'VERSUS_TOKEN' ;;
    osk) printf 'OSK_VERSUS_TOKEN' ;;
    serwispro) printf 'SERWISPRO_VERSUS_TOKEN' ;;
    eskarbonka) printf 'ESKARBONKA_VERSUS_TOKEN' ;;
    epapug) printf 'EPAPUG_VERSUS_TOKEN' ;;
    osiedle) printf 'OSIEDLE_VERSUS_TOKEN' ;;
    *) die "brak mapy tokenu dla $1" ;;
  esac
}

token_in_env_status() {
  local env_file="$1" key="$2" count
  if [ ! -f "$env_file" ]; then
    printf 'brak'
    return 0
  fi
  # Tylko liczba linii z nazwą klucza; wartość nigdy nie jest czytana.
  count="$(grep -c -- "^${key}=" "$env_file" 2>/dev/null || true)"
  case "${count:-0}" in
    0|"") printf 'brak' ;;
    *) printf 'jest' ;;
  esac
}

profile_in_store_status() {
  local app="$1"
  if [ ! -f "$PROFILES_FILE" ]; then
    printf 'nie'
    return 0
  fi
  "$PYTHON_BIN" - "$PROFILES_FILE" "$app" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        data = json.load(handle)
except (OSError, ValueError):
    print("nie")
    raise SystemExit(0)
apps = data.get("apps") if isinstance(data, dict) else None
print("tak" if isinstance(apps, dict) and sys.argv[2] in apps else "nie")
PY
}

container_health_status() {
  local app="$1" service id state
  service="$(service_name "$app")"
  id="$("$DOCKER_BIN" ps \
    --filter "label=com.docker.compose.project=$FLEET_PROJECT" \
    --filter "label=com.docker.compose.service=$service" \
    --format '{{.ID}}' 2>/dev/null | sed -n '1p' || true)"
  if [ -z "$id" ]; then
    printf 'nie'
    return 0
  fi
  state="$("$DOCKER_BIN" inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$id" 2>/dev/null || true)"
  case "$state" in
    healthy|running) printf 'tak' ;;
    *) printf 'nie' ;;
  esac
}

check_all() {
  local app env_file env_status token_status profile_status health_status
  printf 'aplikacja | env_file | token w env | profil | kontener healthy\n'
  for app in "${APPS[@]}"; do
    env_file="$(env_file_for "$app")"
    if [ -f "$env_file" ]; then env_status="tak"; else env_status="NIE"; fi
    token_status="$(token_in_env_status "$env_file" "$(env_token_key "$app")")"
    profile_status="$(profile_in_store_status "$app")"
    health_status="$(container_health_status "$app")"
    printf '%s | %s | %s | %s | %s\n' \
      "$app" "$env_status" "$token_status" "$profile_status" "$health_status"
  done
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

set_state_value() {
  local file="$1" key="$2" value="$3"
  if grep -q "^${key}=" "$file"; then
    sed -i "s|^${key}=.*|${key}=${value}|" "$file"
  else
    printf '%s=%s\n' "$key" "$value" >>"$file"
  fi
  chmod 600 "$file"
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

check_env_file() {
  "$DOCKER_BIN" compose -p "$FLEET_PROJECT" -f "$FLEET_COMPOSE_FILE" \
    config --no-interpolate --format json 2>/dev/null \
    | "$PYTHON_BIN" -c '
import json
import os
import sys

service, expected, compose = sys.argv[1:4]
try:
    data = json.load(sys.stdin)
except ValueError:
    raise SystemExit(1)
services = data.get("services")
if not isinstance(services, dict) or service not in services:
    raise SystemExit(3)
env_files = services[service].get("env_file") or []
if isinstance(env_files, (str, dict)):
    env_files = [env_files]
base = os.path.dirname(os.path.abspath(compose))
expected_path = os.path.realpath(expected)
for entry in env_files:
    if isinstance(entry, str):
        path = entry
    elif isinstance(entry, dict):
        path = entry.get("path")
    else:
        path = None
    if not path:
        continue
    if not os.path.isabs(path):
        path = os.path.join(base, path)
    if os.path.realpath(path) == expected_path:
        raise SystemExit(0)
raise SystemExit(2)
' "$(service_name "$APP")" "$(env_file_for "$APP")" "$FLEET_COMPOSE_FILE"
}

versus_has_profiles_env() {
  grep -Fqx "EDGE_APP_PROFILES_FILE=$VERSUS_PROFILES_CONTAINER_PATH" \
    < <("$DOCKER_BIN" inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$VERSUS_CONTAINER" 2>/dev/null)
}

product_container() {
  "$DOCKER_BIN" compose -p "$FLEET_PROJECT" -f "$FLEET_COMPOSE_FILE" ps -q "$(service_name "$APP")" \
    | sed -n '1p'
}

merge_profile() {
  "$PYTHON_BIN" - "$PROFILES_FILE" "$PROFILES_SOURCE" "$APP" \
    "$VERSUS_PROFILES_UID" "$VERSUS_PROFILES_GID" <<'PY'
import json
import os
import sys
import tempfile

profiles_file, source_file, app, uid_arg, gid_arg = sys.argv[1:6]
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

uid = gid = None
try:
    existing = os.stat(profiles_file)
    uid, gid = existing.st_uid, existing.st_gid
except FileNotFoundError:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        uid = int(uid_arg)
        gid = int(gid_arg)

fd, temp = tempfile.mkstemp(dir=parent, prefix=".app-profiles-")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    # Profile nie zawierają sekretów; 0644 pozwala czytać kontenerowi UID 10001.
    os.chmod(temp, 0o644)
    if uid is not None and hasattr(os, "chown") and hasattr(os, "geteuid") and os.geteuid() == 0:
        os.chown(temp, uid, gid)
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

patch_versus_compose() {
  local file="$1" encoded
  encoded="$(printf '%s' "$VERSUS_PROFILES_CONTAINER_PATH" | od -An -tx1 | tr -d ' \n')"
  "$PYTHON_BIN" - "$file" "EDGE_APP_PROFILES_FILE" "$encoded" <<'PY'
import os
import re
import stat
import sys
import tempfile

path, key, encoded = sys.argv[1:4]
value = bytes.fromhex(encoded).decode("utf-8")
try:
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
except OSError as exc:
    raise SystemExit(f"nie można odczytać {path}: {exc}")

def indent_of(line):
    return len(line) - len(line.lstrip(" "))

def is_comment(line):
    return line.lstrip().startswith("#")

service_start = None
service_indent = 0
for index, line in enumerate(lines):
    if is_comment(line) or not line.strip():
        continue
    if re.match(r"^\s*versus:\s*(#.*)?$", line):
        service_start = index
        service_indent = indent_of(line)
        break
if service_start is None or service_indent == 0:
    raise SystemExit(2)

block_end = len(lines)
for index in range(service_start + 1, len(lines)):
    line = lines[index]
    if not line.strip() or is_comment(line):
        continue
    if indent_of(line) <= service_indent:
        block_end = index
        break

env_start = None
for index in range(service_start + 1, block_end):
    if re.match(r"^\s*environment:\s*(#.*)?$", lines[index]):
        env_start = index
        break

changed = False
if env_start is not None:
    header = lines[env_start].split("#", 1)[0].strip()
    if header != "environment:":
        raise SystemExit(3)
    env_indent = indent_of(lines[env_start])
    env_end = block_end
    for index in range(env_start + 1, block_end):
        line = lines[index]
        if not line.strip() or is_comment(line):
            continue
        if indent_of(line) <= env_indent:
            env_end = index
            break

    mapping = re.compile(
        r"^(\s*)['\"]?" + re.escape(key) + r"['\"]?\s*:\s*(.*?)\s*$"
    )
    listed = re.compile(
        r"^(\s*)-\s*['\"]?" + re.escape(key) + r"['\"]?=(.*?)\s*$"
    )
    replaced = False
    for index in range(env_start + 1, env_end):
        line = lines[index]
        match = mapping.match(line)
        if match:
            replaced = True
            if match.group(2) != value:
                lines[index] = f"{match.group(1)}{key}: {value}"
                changed = True
            break
        match = listed.match(line)
        if match:
            replaced = True
            if match.group(2) != value:
                lines[index] = f"{match.group(1)}- {key}={value}"
                changed = True
            break
    if not replaced:
        style_list = False
        for index in range(env_start + 1, env_end):
            stripped = lines[index].strip()
            if stripped and not stripped.startswith("#"):
                style_list = stripped.startswith("-")
                break
        insert_at = env_start + 1
        if style_list:
            lines.insert(insert_at, f"{' ' * (env_indent + 2)}- {key}={value}")
        else:
            lines.insert(insert_at, f"{' ' * (env_indent + 2)}{key}: {value}")
        changed = True
else:
    insert_at = block_end
    while insert_at > service_start + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    child = service_indent + 2
    lines[insert_at:insert_at] = [
        f"{' ' * child}environment:",
        f"{' ' * (child + 2)}{key}: {value}",
    ]
    changed = True

if not changed:
    print("unchanged")
    raise SystemExit(0)

parent = os.path.dirname(os.path.abspath(path)) or "."
fd, temp = tempfile.mkstemp(dir=parent, prefix=".versus-compose-")
try:
    info = os.stat(path)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(temp, stat.S_IMODE(info.st_mode))
    if hasattr(os, "chown"):
        os.chown(temp, info.st_uid, info.st_gid)
    os.replace(temp, path)
except BaseException:
    try:
        os.unlink(temp)
    except OSError:
        pass
    raise
print("changed")
PY
}

activate_versus_profiles_env() {
  local state_file="$1" result
  result="$(patch_versus_compose "$VERSUS_COMPOSE")" \
    || die "nie udało się bezpiecznie dodać EDGE_APP_PROFILES_FILE do $VERSUS_COMPOSE"
  case "$result" in
    changed) set_state_value "$state_file" VERSUS_COMPOSE_CHANGED 1 ;;
    unchanged) ;;
    *) die "nieoczekiwany wynik edycji compose: $result" ;;
  esac
  "$DOCKER_BIN" compose -f "$VERSUS_COMPOSE" up -d >/dev/null
  if ! versus_has_profiles_env; then
    die "po restarcie Versus nadal nie ma EDGE_APP_PROFILES_FILE=$VERSUS_PROFILES_CONTAINER_PATH"
  fi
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
  "$DOCKER_BIN" compose -p "$FLEET_PROJECT" -f "$FLEET_COMPOSE_FILE" \
    up -d --no-deps "$(service_name "$APP")" >/dev/null
}

product_health() {
  local id state _
  id="$(product_container)"
  if [ -z "$id" ]; then
    printf 'product health: brak kontenera\n' >&2
    return 1
  fi
  for _ in 1 2 3 4 5; do
    state="$("$DOCKER_BIN" inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$id" 2>/dev/null || true)"
    case "$state" in
      healthy|running) return 0 ;;
      starting) sleep 2 ;;
      *) break ;;
    esac
  done
  printf 'product health: %s\n' "${state:-brak kontenera}" >&2
  return 1
}

product_has_url_env() {
  local id key
  id="$(product_container)"
  [ -n "$id" ] || return 1
  key="$(env_url_key "$APP")"
  grep -Fqx "${key}=${VERSUS_URL}" \
    < <("$DOCKER_BIN" inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$id" 2>/dev/null)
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
  local env_file service env_status=0 versus_status token_status
  env_file="$(env_file_for "$APP")"
  service="$(service_name "$APP")"
  check_env_file || env_status=$?
  if versus_has_profiles_env; then
    versus_status="tak"
  else
    versus_status="nie (--apply doda do $VERSUS_COMPOSE)"
  fi
  if [ -f "$env_file" ] && [ -n "$(read_env_value "$env_file" "$(env_token_key "$APP")")" ]; then
    token_status="jest"
  else
    token_status="brak (--apply utworzy)"
  fi

  printf 'APP=%s\n' "$APP"
  printf 'usługa: %s\n' "$service"
  printf 'compose fleet: %s (projekt %s)\n' "$FLEET_COMPOSE_FILE" "$FLEET_PROJECT"
  case "$env_status" in
    0) printf 'env_file: %s (tak)\n' "$env_file" ;;
    2) printf 'env_file: %s (NIE — potrzebny PR w home-server)\n' "$env_file" ;;
    3) printf 'env_file: %s (brak usługi %s w compose)\n' "$env_file" "$service" ;;
    *) printf 'env_file: %s (nie można sprawdzić config)\n' "$env_file" ;;
  esac
  printf 'profile: %s -> %s\n' "$PROFILES_SOURCE" "$PROFILES_FILE"
  printf 'versus EDGE_APP_PROFILES_FILE=%s: %s\n' "$VERSUS_PROFILES_CONTAINER_PATH" "$versus_status"
  printf 'token w env: %s\n' "$token_status"
  printf '%s=%s\n' "$(env_url_key "$APP")" "$VERSUS_URL"
  printf '%s=***\n' "$(env_token_key "$APP")"
  if [ "$env_status" = "2" ]; then
    printf 'UWAGA: przed --apply potrzebny PR w home-server dodający env_file=%s dla usługi %s.\n' "$env_file" "$service"
  fi
}

do_apply() {
  local env_file backup_dir state_file profiles_existed env_existed token token_file
  local env_status=0 versus_patch_needed=0 versus_backup
  env_file="$(env_file_for "$APP")"
  backup_dir="$(backup_dir_for "$APP")"
  state_file="$(state_file_for "$APP")"

  check_env_file || env_status=$?
  case "$env_status" in
    0) ;;
    2) die "usługa $(service_name "$APP") nie ma env_file=$env_file w $FLEET_COMPOSE_FILE. Potrzebny PR w home-server dodający env_file. Nic nie zmieniono." ;;
    3) die "brak usługi $(service_name "$APP") w $FLEET_COMPOSE_FILE. Nic nie zmieniono." ;;
    *) die "nie można sprawdzić env_file w $FLEET_COMPOSE_FILE. Nic nie zmieniono." ;;
  esac

  ensure_source_profile

  if ! versus_has_profiles_env; then
    versus_patch_needed=1
    if [ ! -f "$VERSUS_COMPOSE" ]; then
      die "kontener versus nie ma EDGE_APP_PROFILES_FILE, a brak $VERSUS_COMPOSE. Dodaj zmienną ręcznie."
    fi
  fi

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
      printf 'VERSUS_COMPOSE_EXISTED=0\n'
      printf 'VERSUS_COMPOSE_CHANGED=0\n'
      printf 'BACKUP_VERSUS_COMPOSE=%q\n' ''
      printf 'TOKEN_ID=%q\n' ''
    } >"$state_file"
    chmod 600 "$state_file"
  fi

  if [ "$versus_patch_needed" = "1" ]; then
    versus_backup="$backup_dir/versus-docker-compose.yml"
    if [ ! -f "$versus_backup" ]; then
      cp -p "$VERSUS_COMPOSE" "$versus_backup"
      chmod 600 "$versus_backup"
    fi
    set_state_value "$state_file" VERSUS_COMPOSE_EXISTED 1
    set_state_value "$state_file" BACKUP_VERSUS_COMPOSE "$versus_backup"
  fi

  merge_profile

  if [ "$versus_patch_needed" = "1" ]; then
    activate_versus_profiles_env "$state_file"
  fi

  token="$(read_env_value "$env_file" "$(env_token_key "$APP")")"
  if [ -z "$token" ]; then
    if [ -n "${TOKEN_ID:-}" ]; then
      if ! "$DOCKER_BIN" exec "$VERSUS_CONTAINER" python -m app.security.tokens revoke "$TOKEN_ID" >/dev/null 2>&1; then
        printf 'UWAGA: nie udało się unieważnić poprzedniego tokenu %s\n' "$TOKEN_ID" >&2
      fi
      TOKEN_ID=""
    fi
    create_token
    token="$TOKEN_VALUE"
    set_state_value "$state_file" TOKEN_ID "$TOKEN_ID"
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
  if ! product_has_url_env; then
    printf 'PRODUCT %s: FAIL (brak %s w kontenerze)\n' "$APP" "$(env_url_key "$APP")" >&2
    return 1
  fi
  if ! versus_probe; then
    printf 'PRODUCT %s: FAIL (assistant)\n' "$APP" >&2
    return 1
  fi
  printf 'PRODUCT %s: OK\n' "$APP"
}

do_rollback() {
  local state_file env_file revoke_failed=0 compose_failed=0
  state_file="$(state_file_for "$APP")"
  env_file="$(env_file_for "$APP")"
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

  if [ "${VERSUS_COMPOSE_CHANGED:-0}" = "1" ]; then
    if [ ! -f "${BACKUP_VERSUS_COMPOSE:-}" ]; then
      printf 'UWAGA: brak kopii compose Versus: %s\n' "${BACKUP_VERSUS_COMPOSE:-}" >&2
      compose_failed=1
    else
      cp -p "$BACKUP_VERSUS_COMPOSE" "$VERSUS_COMPOSE"
      "$DOCKER_BIN" compose -f "$VERSUS_COMPOSE" up -d >/dev/null || compose_failed=1
    fi
  fi

  if [ "$revoke_failed" = "1" ] || [ "$compose_failed" = "1" ]; then
    printf 'PRODUCT %s: ROLLBACK częściowy; stan zachowany. Popraw problem i uruchom --rollback ponownie.\n' "$APP" >&2
    return 1
  fi
  rm -f "$state_file"
  printf 'PRODUCT %s: ROLLBACK OK\n' "$APP"
}

main() {
  if [ "${1:-}" = "--check-all" ]; then
    if [ "$#" -ne 1 ]; then
      usage
      die "--check-all nie przyjmuje aplikacji"
    fi
    check_all
    exit 0
  fi
  APP="${1:-}"
  [ -n "$APP" ] || { usage; exit 2; }
  case "$APP" in
    fleettech)
      die "Fleet Tech nie działa na Acerze. Ten skrypt obsługuje tylko usługi z $FLEET_COMPOSE_FILE."
      ;;
    signalsend|signalsend-demo|osk|serwispro|eskarbonka|epapug|osiedle) ;;
    *)
      usage
      die "nieznana aplikacja: $APP"
      ;;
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
