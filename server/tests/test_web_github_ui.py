"""UI: wejście do repozytoriów znika bez zakresu `repos`.

Test logiki widoczności w Node (bez DOM); w CI Node jest dostępny, lokalnie
test jest pomijany, gdy brak `node`.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_github_button_visibility_logic():
    node = shutil.which("node")
    if not node:
        pytest.skip("Brak Node.js")
    result = subprocess.run(
        [node, "--test", str(ROOT / "tests" / "js" / "github-access.test.mjs")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
