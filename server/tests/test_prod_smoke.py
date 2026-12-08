"""Shellcheck i składnia skryptu produkcyjnego smoke."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "prod-smoke.sh"


def _tool(name: str) -> str:
    found = shutil.which(name)
    if found is not None:
        return found
    if os.environ.get("CI"):
        pytest.fail(f"Brak {name} w CI")
    pytest.skip(f"Brak {name} lokalnie")


def test_prod_smoke_script_is_shellcheck_clean():
    assert SCRIPT.is_file()
    result = subprocess.run(
        [_tool("shellcheck"), str(SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_prod_smoke_script_has_valid_bash_syntax():
    if os.name == "nt":
        pytest.skip("bash -n sprawdzane na Linux CI")
    result = subprocess.run(
        [_tool("bash"), "-n", str(SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
