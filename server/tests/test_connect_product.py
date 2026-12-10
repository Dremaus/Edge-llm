"""Testy `deploy/acer/connect-product.sh` na atrapie docker i plików.

Skrypt jest uruchamiany tak jak u właściciela na Acerze, ale z podstawioną
binarką `docker` (skrypt-bash w katalogu tymczasowym). Dzięki temu test nie
dotyka prawdziwego kontenera ani sieci.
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
APPS = ("signalsend", "osk", "serwispro", "eskarbonka", "epapug", "osiedle", "fleettech")
TOKEN = "vs_testtoken_do_not_print_1234567890"
TOKEN_ID = "1234abcd"

DOCKER_STUB = """#!/usr/bin/env bash
set -eu
printf 'docker %s\\n' "$*" >> "${STUB_LOG:?}"
if [ "${1:-}" = "exec" ] && [ "${2:-}" = "-i" ]; then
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
  *" inspect "*)
    printf '%s\\n' "${STUB_HEALTH:-healthy}"
    ;;
esac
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
        self.data = root / "data"
        self.compose = root / "compose"
        self.backups = root / "backups"
        self.state = root / "state"
        self.tmp = root / "tmp"
        self.bin = root / "bin"
        self.log = root / "stub.log"
        self.profiles_file = self.data / "app-profiles.json"
        self.env_file = self.compose / "signalsend.env"
        for directory in (self.data, self.compose, self.backups, self.state, self.tmp, self.bin):
            directory.mkdir(parents=True, exist_ok=True)
        self._write_stub("docker", DOCKER_STUB)
        (self.compose / "signalsend.yml").write_text(
            "services:\n  signalsend:\n    image: signalsend:test\n",
            encoding="utf-8",
        )
        self.env = self._base_env()

    @staticmethod
    def _posix(path: Path) -> str:
        return path.resolve().as_posix()

    def _write_stub(self, name: str, body: str) -> None:
        target = self.bin / name
        target.write_text(body, encoding="utf-8", newline="\n")
        target.chmod(0o755)

    def _base_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env.update(
            {
                "VERSUS_DATA_DIR": self._posix(self.data),
                "VERSUS_PROFILES_FILE": self._posix(self.profiles_file),
                "VERSUS_PRODUCT_PROFILES": self._posix(PRODUCT_PROFILES),
                "FLEET_COMPOSE_DIR": self._posix(self.compose),
                "VERSUS_BACKUP_DIR": self._posix(self.backups),
                "VERSUS_STATE_DIR": self._posix(self.state),
                "VERSUS_URL": "http://versus:8088",
                "DOCKER_BIN": self._posix(self.bin / "docker"),
                "PYTHON_BIN": self._posix(Path(sys.executable)),
                "STUB_LOG": self._posix(self.log),
                "STUB_TOKEN": TOKEN,
                "STUB_TOKEN_ID": TOKEN_ID,
                "TMPDIR": self._posix(self.tmp),
            }
        )
        return env

    def run(self, *args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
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


def test_dry_run_changes_nothing(harness: Harness) -> None:
    original = harness.mount_original_profiles()
    harness.env_file.write_text("OTHER=1\n", encoding="utf-8")

    result = harness.run("signalsend", "--dry-run")

    assert result.returncode == 0, result.stderr
    assert "DRY-RUN: nic nie zmieniono" in result.stdout
    assert "VERSUS_TOKEN=***" in result.stdout
    assert harness.profiles_file.read_text(encoding="utf-8") == original
    assert harness.env_file.read_text(encoding="utf-8") == "OTHER=1\n"
    assert not harness.log.exists()


def test_apply_merges_profile_writes_env_and_does_not_print_token(harness: Harness) -> None:
    original = harness.mount_original_profiles()
    harness.env_file.write_text("OTHER=1\n", encoding="utf-8")

    result = harness.run("signalsend", "--apply")

    assert result.returncode == 0, result.stderr
    assert "PRODUCT signalsend: OK" in result.stdout
    assert_no_token(result.stdout)
    assert_no_token(result.stderr)

    merged = json.loads(harness.profiles_file.read_text(encoding="utf-8"))
    assert "keepme" in merged["apps"]
    assert merged["apps"]["signalsend"]["provider"] == "groq"
    assert merged["apps"]["signalsend"]["data_class"] == "production"
    assert merged["apps"]["signalsend"]["tokens_per_min"] > 0

    env_text = harness.env_file.read_text(encoding="utf-8")
    assert "VERSUS_URL=http://versus:8088" in env_text
    assert f"VERSUS_TOKEN={TOKEN}" in env_text
    assert "OTHER=1" in env_text
    assert_no_token(harness.log_text())

    state_text = (harness.state / "signalsend.state").read_text(encoding="utf-8")
    assert f"TOKEN_ID={TOKEN_ID}" in state_text
    assert_no_token(state_text)

    backup = harness.backups / "signalsend"
    assert (backup / "app-profiles.json").read_text(encoding="utf-8") == original
    assert (backup / "product.env").read_text(encoding="utf-8") == "OTHER=1\n"
    assert "add-service" in harness.log_text()
    assert "compose" in harness.log_text()
    assert "probe token=ok" in harness.log_text()

    if os.name != "nt":
        assert stat.S_IMODE(harness.env_file.stat().st_mode) == 0o600
        assert stat.S_IMODE((harness.state / "signalsend.state").stat().st_mode) == 0o600


def test_apply_is_idempotent_and_keeps_single_token(harness: Harness) -> None:
    harness.mount_original_profiles()

    first = harness.run("signalsend", "--apply")
    assert first.returncode == 0, first.stderr
    first_env = harness.env_file.read_text(encoding="utf-8")
    first_state = (harness.state / "signalsend.state").read_text(encoding="utf-8")

    second = harness.run("signalsend", "--apply")
    assert second.returncode == 0, second.stderr
    assert harness.env_file.read_text(encoding="utf-8") == first_env
    assert (harness.state / "signalsend.state").read_text(encoding="utf-8") == first_state
    assert harness.log_text().count("add-service") == 1
    assert len(
        [line for line in harness.log_text().splitlines() if line.startswith("docker compose")]
    ) == 2


def test_rollback_restores_files_and_revokes_token(harness: Harness) -> None:
    original = harness.mount_original_profiles()
    harness.env_file.write_text("OTHER=1\n", encoding="utf-8")

    applied = harness.run("signalsend", "--apply")
    assert applied.returncode == 0, applied.stderr

    rolled = harness.run("signalsend", "--rollback")
    assert rolled.returncode == 0, rolled.stderr
    assert "PRODUCT signalsend: ROLLBACK OK" in rolled.stdout
    assert harness.profiles_file.read_text(encoding="utf-8") == original
    assert harness.env_file.read_text(encoding="utf-8") == "OTHER=1\n"
    assert not (harness.state / "signalsend.state").exists()
    assert f"revoke {TOKEN_ID}" in harness.log_text()
    assert "compose" in harness.log_text()


def test_rollback_removes_new_files_and_restarts_without_env(harness: Harness) -> None:
    harness.mount_original_profiles()
    harness.profiles_file.unlink()
    harness.env_file.unlink(missing_ok=True)

    applied = harness.run("signalsend", "--apply")
    assert applied.returncode == 0, applied.stderr
    assert harness.env_file.exists()
    assert harness.profiles_file.exists()

    rolled = harness.run("signalsend", "--rollback")
    assert rolled.returncode == 0, rolled.stderr
    assert not harness.env_file.exists()
    assert not harness.profiles_file.exists()
    compose_lines = [
        line
        for line in harness.log_text().splitlines()
        if line.startswith("docker compose") and " up " in line
    ]
    assert compose_lines
    assert "--env-file" not in compose_lines[-1]


def test_existing_token_is_reused_and_not_revoked(harness: Harness) -> None:
    harness.mount_original_profiles()
    harness.env_file.write_text(f"VERSUS_TOKEN={TOKEN}\n", encoding="utf-8")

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


@pytest.mark.parametrize("app", APPS)
def test_dry_run_knows_every_product(harness: Harness, app: str) -> None:
    result = harness.run(app, "--dry-run")
    assert result.returncode == 0, result.stderr
    assert f"APP={app}" in result.stdout
    assert "DRY-RUN: nic nie zmieniono" in result.stdout


def test_unknown_app_is_rejected(harness: Harness) -> None:
    result = harness.run("nieznany", "--dry-run")
    assert result.returncode != 0
    assert "nieznana aplikacja" in result.stderr
