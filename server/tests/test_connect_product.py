"""Testy `deploy/acer/connect-product.sh` na atrapie docker i plików.

Odwzorowany jest rzeczywisty układ Acera: jeden compose `fleet-home`, env_file
wykrywany przez `docker compose config`, compose Versus poza repo i kontener
`versus` z `EDGE_APP_PROFILES_FILE`. Test nie dotyka prawdziwego kontenera.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "deploy" / "acer" / "connect-product.sh"
PRODUCT_PROFILES = ROOT / "deploy" / "acer" / "app-profiles.products.json"
TOKEN = "vs_testtoken_do_not_print_1234567890"
TOKEN_ID = "1234abcd"

APP_SERVICE = {
    "signalsend": "signalsend",
    "signalsend-demo": "signalsend-demo",
    "osk": "osk-control",
    "serwispro": "serwispro",
    "eskarbonka": "eskarbonka",
    "epapug": "epapug",
    "osiedle": "osiedle-demo",
}
APP_ENV = {
    "signalsend": "signalsend.env",
    "signalsend-demo": "signalsend-demo.env",
    "osk": "osk.env",
    "serwispro": "serwispro.env",
    "eskarbonka": "eskarbonka.env",
    "epapug": "epapug.env",
    "osiedle": "osiedle-demo.env",
}
APP_URL_KEY = {
    "signalsend": "VERSUS_URL",
    "signalsend-demo": "VERSUS_URL",
    "osk": "OSK_VERSUS_URL",
    "serwispro": "SERWISPRO_VERSUS_URL",
    "eskarbonka": "ESKARBONKA_VERSUS_URL",
    "epapug": "EPAPUG_VERSUS_URL",
    "osiedle": "OSIEDLE_VERSUS_URL",
}
READY = {"signalsend", "signalsend-demo", "osk"}

DOCKER_STUB = """#!/usr/bin/env bash
set -eu
printf 'docker %s\\n' "$*" >> "${STUB_LOG:?}"

if [ "${1:-}" = "ps" ]; then
  service=""
  for arg in "$@"; do
    case "$arg" in
      label=com.docker.compose.service=*) service="${arg#*=}" ;;
    esac
  done
  if [ -n "$service" ]; then
    printf 'cid-%s\\n' "$service"
  fi
  exit 0
fi

if [ "${1:-}" = "compose" ]; then
  joined=" $* "
  case "$joined" in
    *" config "*)
      if [ "${STUB_CONFIG_FAIL:-0}" = "1" ]; then
        exit 1
      fi
      if [[ "$joined" == *" --no-interpolate "* ]]; then
        cat "${STUB_CONFIG_FILE:?}"
      else
        cat "${STUB_CONFIG_STRIPPED_FILE:?}"
      fi
      exit 0
      ;;
    *" ps -q "*)
      printf 'cid-%s\\n' "${!#}"
      exit 0
      ;;
    *" up -d "*)
      if [ -n "${STUB_VERSUS_COMPOSE:-}" ] && [[ "$joined" == *"${STUB_VERSUS_COMPOSE}"* ]]; then
        if [ "${STUB_SKIP_VERSUS_ENV:-0}" != "1" ]; then
          if grep -q 'EDGE_APP_PROFILES_FILE' "$STUB_VERSUS_COMPOSE"; then
            if ! grep -q '^EDGE_APP_PROFILES_FILE=' "$STUB_VERSUS_ENV_FILE"; then
              printf 'EDGE_APP_PROFILES_FILE=%s\\n' "${STUB_VERSUS_PROFILES_PATH:?}" >> "$STUB_VERSUS_ENV_FILE"
            fi
          elif grep -q '^EDGE_APP_PROFILES_FILE=' "$STUB_VERSUS_ENV_FILE"; then
            grep -v '^EDGE_APP_PROFILES_FILE=' "$STUB_VERSUS_ENV_FILE" > "${STUB_VERSUS_ENV_FILE}.tmp" || true
            mv "${STUB_VERSUS_ENV_FILE}.tmp" "$STUB_VERSUS_ENV_FILE"
          fi
        fi
      fi
      exit 0
      ;;
  esac
  exit 0
fi

if [ "${1:-}" = "inspect" ]; then
  format="${3:-}"
  target="${4:-}"
  case "$format" in
    *State.Health*) printf '%s\\n' "${STUB_HEALTH:-healthy}" ;;
    *Config.Env*)
      if [ "$target" = "${VERSUS_CONTAINER:-versus}" ]; then
        cat "${STUB_VERSUS_ENV_FILE:?}"
      else
        cat "${STUB_PRODUCT_ENV_FILE:?}"
      fi
      ;;
    *) printf 'running\\n' ;;
  esac
  exit 0
fi

if [ "${1:-}" = "exec" ]; then
  if [ "${2:-}" = "-i" ]; then
    token=""
    IFS= read -r token || true
    case "$token" in
      vs_*) printf 'probe token=ok\\n' >> "${STUB_LOG:?}" ;;
      *) printf 'probe bad token\\n' >&2; exit 3 ;;
    esac
    if [ "${STUB_FAIL_PROBE:-0}" = "1" ]; then
      exit 1
    fi
    printf 'OK\\n'
    exit 0
  fi
  case " $* " in
    *" add-service "*)
      if [ "${STUB_FAIL_EXEC:-0}" = "1" ]; then
        printf 'boom\\n' >&2
        exit 1
      fi
      printf '%s\\n%s\\n' "${STUB_TOKEN_ID:?}" "${STUB_TOKEN:?}"
      ;;
    *" revoke "*)
      if [ "${STUB_FAIL_REVOKE:-0}" = "1" ]; then
        exit 1
      fi
      printf 'unieważniono\\n'
      ;;
  esac
  exit 0
fi

exit 0
"""


def _find_bash() -> str | None:
    candidates = [os.environ.get("BASH_BIN"), shutil.which("bash")]
    candidates.append(r"C:\Program Files\Git\bin\bash.exe")
    for candidate in candidates:
        if not candidate or not Path(candidate).exists():
            continue
        try:
            probe = subprocess.run(
                [candidate, "-c", "printf ok"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
        except OSError:
            continue
        if probe.returncode == 0 and "ok" in probe.stdout:
            return candidate
    return None


BASH = _find_bash()
pytestmark = pytest.mark.skipif(BASH is None, reason="wymaga bash (Git Bash albo Linux)")


class Harness:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.fleet = root / "fleet"
        self.versus_dir = root / "versus"
        self.versus_data = self.versus_dir / "data"
        self.bin = root / "bin"
        self.backups = root / "backups"
        self.state = root / "state"
        self.tmp = root / "tmp"
        self.log = root / "stub.log"
        self.fleet_compose = self.fleet / "docker-compose.yml"
        self.versus_compose = self.versus_dir / "docker-compose.yml"
        self.profiles_file = self.versus_data / "app-profiles.json"
        self.config_file = root / "compose-config.json"
        self.config_stripped_file = root / "compose-config-stripped.json"
        self.versus_env_file = root / "versus-container.env"
        self.product_env_file = root / "product-container.env"
        for directory in (
            self.fleet,
            self.versus_data,
            self.bin,
            self.backups,
            self.state,
            self.tmp,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        self._write_stub()
        self.fleet_compose.write_text("services: {}\n", encoding="utf-8")
        self.versus_compose.write_text(
            "services:\n"
            "  versus:\n"
            "    image: versus:test\n"
            "    environment:\n"
            "      EDGE_PROVIDER: nvidia\n"
            "    volumes:\n"
            "      - ./data:/data\n",
            encoding="utf-8",
        )
        self.versus_env_file.write_text("PATH=/usr/bin\n", encoding="utf-8")
        self.set_product_env("VERSUS_URL")
        self.write_config()
        self.env = self._base_env()

    @staticmethod
    def _posix(path: Path) -> str:
        return path.resolve().as_posix()

    def _write_stub(self) -> None:
        target = self.bin / "docker"
        target.write_text(DOCKER_STUB, encoding="utf-8", newline="\n")
        target.chmod(0o755)

    def env_file_for(self, app: str) -> Path:
        return self.fleet / APP_ENV[app]

    def _base_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env.update(
            {
                "FLEET_COMPOSE_FILE": self._posix(self.fleet_compose),
                "FLEET_PROJECT": "fleet-home",
                "VERSUS_COMPOSE_FILE": self._posix(self.versus_compose),
                "VERSUS_DATA_DIR": self._posix(self.versus_data),
                "VERSUS_PROFILES_FILE": self._posix(self.profiles_file),
                "VERSUS_BACKUP_DIR": self._posix(self.backups),
                "VERSUS_STATE_DIR": self._posix(self.state),
                "VERSUS_CONTAINER": "versus",
                "VERSUS_PROFILES_CONTAINER_PATH": "/data/app-profiles.json",
                "VERSUS_URL": "http://versus:8088",
                "DOCKER_BIN": self._posix(self.bin / "docker"),
                "PYTHON_BIN": self._posix(Path(sys.executable)),
                "STUB_LOG": self._posix(self.log),
                "STUB_TOKEN": TOKEN,
                "STUB_TOKEN_ID": TOKEN_ID,
                "STUB_CONFIG_FILE": self._posix(self.config_file),
                "STUB_CONFIG_STRIPPED_FILE": self._posix(self.config_stripped_file),
                "STUB_VERSUS_ENV_FILE": self._posix(self.versus_env_file),
                "STUB_PRODUCT_ENV_FILE": self._posix(self.product_env_file),
                "STUB_VERSUS_COMPOSE": self._posix(self.versus_compose),
                "STUB_VERSUS_PROFILES_PATH": "/data/app-profiles.json",
                "TMPDIR": self._posix(self.tmp),
            }
        )
        return env

    def run(
        self, *args: str, extra_env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.env)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [BASH, SCRIPT.as_posix(), *args],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )

    def log_text(self) -> str:
        return self.log.read_text(encoding="utf-8") if self.log.exists() else ""

    def set_product_env(self, key: str) -> None:
        self.product_env_file.write_text(
            f"{key}=http://versus:8088\nPATH=/usr/bin\n", encoding="utf-8"
        )

    def write_config(self, services: dict[str, list[str] | None] | None = None) -> None:
        if services is None:
            services = {}
            for app, service in APP_SERVICE.items():
                services[service] = [self._posix(self.env_file_for(app))] if app in READY else None
        data: dict[str, dict[str, object]] = {"services": {}}
        for service, files in services.items():
            entry: dict[str, object] = {}
            if files:
                entry["env_file"] = [{"path": path} for path in files]
            data["services"][service] = entry
        self.config_file.write_text(json.dumps(data), encoding="utf-8")
        stripped = {"services": {service: {} for service in data["services"]}}
        self.config_stripped_file.write_text(json.dumps(stripped), encoding="utf-8")

    def mount_original_profiles(self) -> str:
        original = json.dumps(
            {
                "apps": {
                    "keepme": {
                        "name": "Keep",
                        "system": "Nie ruszaj mnie.",
                        "models": ["main"],
                    }
                }
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n"
        self.profiles_file.write_text(original, encoding="utf-8")
        return original


@pytest.fixture()
def harness(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def assert_no_token(text: str) -> None:
    assert TOKEN not in text


def compose_lines(harness: Harness, *, versus: bool = False) -> list[str]:
    marker = harness._posix(harness.versus_compose) if versus else harness._posix(harness.fleet_compose)
    return [
        line
        for line in harness.log_text().splitlines()
        if line.startswith("docker compose") and marker in line and " up -d" in line
    ]


def test_dry_run_ready_service_changes_nothing(harness: Harness) -> None:
    original = harness.mount_original_profiles()
    harness.env_file_for("signalsend").write_text("OTHER=1\n", encoding="utf-8")
    versus_before = harness.versus_compose.read_text(encoding="utf-8")

    result = harness.run("signalsend", "--dry-run")

    assert result.returncode == 0, result.stderr
    assert "DRY-RUN: nic nie zmieniono" in result.stdout
    assert "env_file:" in result.stdout and "(tak)" in result.stdout
    assert "EDGE_APP_PROFILES_FILE=/data/app-profiles.json: nie" in result.stdout
    assert "add-service" not in harness.log_text()
    assert " up -d " not in harness.log_text()
    assert harness.versus_compose.read_text(encoding="utf-8") == versus_before
    assert harness.profiles_file.read_text(encoding="utf-8") == original
    assert harness.env_file_for("signalsend").read_text(encoding="utf-8") == "OTHER=1\n"


@pytest.mark.parametrize("app", ["signalsend", "osk"])
def test_dry_run_detects_env_file_without_interpolation(harness: Harness, app: str) -> None:
    result = harness.run(app, "--dry-run")

    assert result.returncode == 0, result.stderr
    env_line = next(
        line for line in result.stdout.splitlines() if line.startswith("env_file:")
    )
    assert "(tak)" in env_line, env_line
    assert "NIE" not in env_line


def test_dry_run_reports_missing_env_file(harness: Harness) -> None:
    result = harness.run("serwispro", "--dry-run")

    assert result.returncode == 0, result.stderr
    assert "env_file:" in result.stdout and "NIE" in result.stdout
    assert "potrzebny PR w home-server" in result.stdout
    assert "add-service" not in harness.log_text()
    assert not harness.profiles_file.exists()
    assert not harness.env_file_for("serwispro").exists()


def test_fleettech_is_refused(harness: Harness) -> None:
    result = harness.run("fleettech", "--dry-run")

    assert result.returncode != 0
    assert "Fleet Tech nie działa na Acerze" in result.stderr
    assert not harness.log.exists()


def test_apply_ready_service_uses_fleet_compose_and_patches_versus(harness: Harness) -> None:
    original_profiles = harness.mount_original_profiles()
    original_versus = harness.versus_compose.read_text(encoding="utf-8")
    harness.env_file_for("signalsend").write_text("OTHER=1\n", encoding="utf-8")

    result = harness.run("signalsend", "--apply")

    assert result.returncode == 0, result.stderr
    assert "PRODUCT signalsend: OK" in result.stdout
    assert_no_token(result.stdout)
    assert_no_token(result.stderr)

    merged = json.loads(harness.profiles_file.read_text(encoding="utf-8"))
    assert "keepme" in merged["apps"]
    assert merged["apps"]["signalsend"]["provider"] == "groq"
    assert merged["apps"]["signalsend"]["data_class"] == "production"

    env_text = harness.env_file_for("signalsend").read_text(encoding="utf-8")
    assert "VERSUS_URL=http://versus:8088" in env_text
    assert f"VERSUS_TOKEN={TOKEN}" in env_text
    assert "OTHER=1" in env_text
    assert_no_token(harness.log_text())

    state_text = (harness.state / "signalsend.state").read_text(encoding="utf-8")
    assert f"TOKEN_ID={TOKEN_ID}" in state_text
    assert "VERSUS_COMPOSE_CHANGED=1" in state_text
    assert_no_token(state_text)

    backup = harness.backups / "signalsend"
    assert (backup / "app-profiles.json").read_text(encoding="utf-8") == original_profiles
    assert (backup / "product.env").read_text(encoding="utf-8") == "OTHER=1\n"
    assert (backup / "versus-docker-compose.yml").read_text(encoding="utf-8") == original_versus

    patched = harness.versus_compose.read_text(encoding="utf-8")
    assert "EDGE_APP_PROFILES_FILE: /data/app-profiles.json" in patched
    assert "EDGE_APP_PROFILES_FILE=/data/app-profiles.json" in harness.versus_env_file.read_text(
        encoding="utf-8"
    )

    fleet_ups = compose_lines(harness)
    assert len(fleet_ups) == 1
    assert " -p fleet-home " in fleet_ups[0]
    assert " --no-deps signalsend" in fleet_ups[0]
    assert "--env-file" not in fleet_ups[0]
    assert len(compose_lines(harness, versus=True)) == 1

    assert "probe token=ok" in harness.log_text()
    assert "add-service" in harness.log_text()

    if os.name != "nt":
        assert stat.S_IMODE(harness.env_file_for("signalsend").stat().st_mode) == 0o600
        assert stat.S_IMODE((harness.state / "signalsend.state").stat().st_mode) == 0o600
        assert stat.S_IMODE(harness.profiles_file.stat().st_mode) == 0o644


@pytest.mark.parametrize("app", ["signalsend-demo", "osk", "osiedle"])
def test_apply_maps_application_to_service_and_env(harness: Harness, app: str) -> None:
    harness.write_config({APP_SERVICE[app]: [harness._posix(harness.env_file_for(app))]})
    harness.set_product_env(APP_URL_KEY[app])

    result = harness.run(app, "--apply")

    assert result.returncode == 0, result.stderr
    env_text = harness.env_file_for(app).read_text(encoding="utf-8")
    assert f"{APP_URL_KEY[app]}=http://versus:8088" in env_text
    assert f"{APP_URL_KEY[app].replace('_URL', '_TOKEN')}={TOKEN}" in env_text
    fleet_ups = compose_lines(harness)
    assert len(fleet_ups) == 1
    assert f"--no-deps {APP_SERVICE[app]}" in fleet_ups[0]
    merged = json.loads(harness.profiles_file.read_text(encoding="utf-8"))
    assert app in merged["apps"]
    if app in {"signalsend-demo", "osk"}:
        assert merged["apps"][app]["data_class"] == "demo"


def test_apply_without_env_file_stops_before_token(harness: Harness) -> None:
    original = harness.mount_original_profiles()

    result = harness.run("serwispro", "--apply")

    assert result.returncode != 0
    assert "Potrzebny PR w home-server" in result.stderr
    assert "add-service" not in harness.log_text()
    assert " up -d " not in harness.log_text()
    assert harness.profiles_file.read_text(encoding="utf-8") == original
    assert not harness.env_file_for("serwispro").exists()
    assert not (harness.state / "serwispro.state").exists()
    assert not (harness.backups / "serwispro").exists()


def test_apply_with_wrong_env_file_stops_before_token(harness: Harness) -> None:
    wrong = harness.fleet / "other.env"
    wrong.write_text("X=1\n", encoding="utf-8")
    harness.write_config({"signalsend": [harness._posix(wrong)]})

    result = harness.run("signalsend", "--apply")

    assert result.returncode != 0
    assert "Potrzebny PR w home-server" in result.stderr
    assert "add-service" not in harness.log_text()
    assert not harness.env_file_for("signalsend").exists()


def test_apply_stops_when_versus_container_lacks_profiles_env(harness: Harness) -> None:
    result = harness.run(
        "signalsend", "--apply", extra_env={"STUB_SKIP_VERSUS_ENV": "1"}
    )

    assert result.returncode != 0
    assert "po restarcie Versus nadal nie ma EDGE_APP_PROFILES_FILE" in result.stderr
    assert "add-service" not in harness.log_text()
    assert "EDGE_APP_PROFILES_FILE" in harness.versus_compose.read_text(encoding="utf-8")


def test_apply_fails_when_product_url_missing(harness: Harness) -> None:
    harness.product_env_file.write_text("PATH=/usr/bin\n", encoding="utf-8")

    result = harness.run("signalsend", "--apply")

    assert result.returncode != 0
    assert "brak VERSUS_URL w kontenerze" in result.stderr
    assert "probe token=ok" not in harness.log_text()


def test_apply_is_idempotent_and_keeps_single_token(harness: Harness) -> None:
    harness.mount_original_profiles()

    first = harness.run("signalsend", "--apply")
    assert first.returncode == 0, first.stderr
    first_env = harness.env_file_for("signalsend").read_text(encoding="utf-8")
    first_state = (harness.state / "signalsend.state").read_text(encoding="utf-8")
    first_versus = harness.versus_compose.read_text(encoding="utf-8")

    second = harness.run("signalsend", "--apply")
    assert second.returncode == 0, second.stderr
    assert harness.env_file_for("signalsend").read_text(encoding="utf-8") == first_env
    assert (harness.state / "signalsend.state").read_text(encoding="utf-8") == first_state
    assert harness.versus_compose.read_text(encoding="utf-8") == first_versus
    assert harness.log_text().count("add-service") == 1
    assert len(compose_lines(harness)) == 2
    assert len(compose_lines(harness, versus=True)) == 1


def test_rollback_restores_profiles_env_and_versus_compose(harness: Harness) -> None:
    original_profiles = harness.mount_original_profiles()
    original_versus = harness.versus_compose.read_text(encoding="utf-8")
    harness.env_file_for("signalsend").write_text("OTHER=1\n", encoding="utf-8")

    applied = harness.run("signalsend", "--apply")
    assert applied.returncode == 0, applied.stderr

    rolled = harness.run("signalsend", "--rollback")

    assert rolled.returncode == 0, rolled.stderr
    assert "PRODUCT signalsend: ROLLBACK OK" in rolled.stdout
    assert harness.profiles_file.read_text(encoding="utf-8") == original_profiles
    assert harness.env_file_for("signalsend").read_text(encoding="utf-8") == "OTHER=1\n"
    assert harness.versus_compose.read_text(encoding="utf-8") == original_versus
    assert "EDGE_APP_PROFILES_FILE=" not in harness.versus_env_file.read_text(encoding="utf-8")
    assert not (harness.state / "signalsend.state").exists()
    assert "revoke 1234abcd" in harness.log_text()
    assert len(compose_lines(harness)) == 2


def test_rollback_removes_files_created_by_apply(harness: Harness) -> None:
    original_versus = harness.versus_compose.read_text(encoding="utf-8")

    applied = harness.run("signalsend", "--apply")
    assert applied.returncode == 0, applied.stderr
    assert harness.profiles_file.exists()
    assert harness.env_file_for("signalsend").exists()

    rolled = harness.run("signalsend", "--rollback")

    assert rolled.returncode == 0, rolled.stderr
    assert not harness.profiles_file.exists()
    assert not harness.env_file_for("signalsend").exists()
    assert harness.versus_compose.read_text(encoding="utf-8") == original_versus


def test_existing_token_is_reused_and_not_revoked(harness: Harness) -> None:
    harness.mount_original_profiles()
    harness.env_file_for("signalsend").write_text(
        f"VERSUS_TOKEN={TOKEN}\n", encoding="utf-8"
    )

    applied = harness.run("signalsend", "--apply")
    assert applied.returncode == 0, applied.stderr
    assert "add-service" not in harness.log_text()
    assert "probe token=ok" in harness.log_text()

    state_text = (harness.state / "signalsend.state").read_text(encoding="utf-8")
    assert "TOKEN_ID=''" in state_text or "TOKEN_ID=\n" in state_text

    rolled = harness.run("signalsend", "--rollback")
    assert rolled.returncode == 0, rolled.stderr
    assert "revoke " not in harness.log_text()


def test_failed_token_creation_does_not_leak_token(harness: Harness) -> None:
    harness.mount_original_profiles()

    result = harness.run("signalsend", "--apply", extra_env={"STUB_FAIL_EXEC": "1"})

    assert result.returncode != 0
    assert "nie udało się utworzyć tokenu" in result.stderr
    assert_no_token(result.stdout)
    assert_no_token(result.stderr)
    assert_no_token(harness.log_text())


def test_unknown_app_is_rejected(harness: Harness) -> None:
    result = harness.run("nieznany", "--dry-run")
    assert result.returncode != 0
    assert "nieznana aplikacja" in result.stderr


def test_check_all_reports_table_and_does_not_write(harness: Harness) -> None:
    harness.env_file_for("osk").write_text(
        f"OSK_VERSUS_URL=http://versus:8088\nOSK_VERSUS_TOKEN={TOKEN}\nOTHER=1\n",
        encoding="utf-8",
    )
    harness.profiles_file.write_text(
        json.dumps(
            {
                "apps": {
                    "osk": {
                        "name": "OSK",
                        "system": "test",
                        "models": ["m"],
                    },
                    "signalsend": {
                        "name": "SignalSend",
                        "system": "test",
                        "models": ["m"],
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    watched = [
        harness.profiles_file,
        harness.env_file_for("osk"),
        harness.versus_compose,
    ]
    before = {str(path): path.read_bytes() for path in watched}

    result = harness.run("--check-all")

    assert result.returncode == 0, result.stderr
    assert "aplikacja | env_file | token w env | profil | kontener healthy" in result.stdout

    def row(app: str) -> list[str]:
        line = next(
            line for line in result.stdout.splitlines() if line.startswith(f"{app} | ")
        )
        return [part.strip() for part in line.split("|")]

    assert row("osk") == ["osk", "tak", "jest", "tak", "tak"]
    assert row("signalsend") == ["signalsend", "NIE", "brak", "tak", "tak"]
    assert row("serwispro") == ["serwispro", "NIE", "brak", "nie", "tak"]
    assert TOKEN not in result.stdout
    assert TOKEN not in result.stderr
    assert "add-service" not in harness.log_text()
    assert "up -d" not in harness.log_text()

    after = {str(path): path.read_bytes() for path in watched}
    assert after == before
    assert list(harness.state.iterdir()) == []
    assert list(harness.backups.iterdir()) == []
