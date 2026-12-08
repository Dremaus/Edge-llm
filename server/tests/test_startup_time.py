"""Budżet startu: import + create_app bez ciężkich modułów opcjonalnych."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
START_BUDGET_MS = 5000

CODE = r"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

base = Path(tempfile.mkdtemp(prefix="versus-start-test-"))
try:
    started = time.perf_counter()
    from app.config import Settings
    from app.main import create_app

    settings = Settings(
        provider="nvidia",
        nvidia_api_key="test",
        app_profiles_file=str(base / "profiles.json"),
        tokens_file=str(base / "tokens.json"),
        db_file=str(base / "versus.db"),
        pairing_file=str(base / "pairing.json"),
        files_dir=str(base / "files"),
        sandbox_dir=str(base / "sandbox"),
    )
    app = create_app(settings)
    elapsed_ms = (time.perf_counter() - started) * 1000
    print(json.dumps({
        "ms": elapsed_ms,
        "routes": len(app.routes),
        "langgraph": "langgraph" in sys.modules,
        "pypdf": "pypdf" in sys.modules,
        "openpyxl": "openpyxl" in sys.modules,
    }))
finally:
    shutil.rmtree(base, ignore_errors=True)
"""


def test_cold_start_within_budget_and_heavy_imports_deferred():
    secret_markers = ("KEY", "TOKEN", "SECRET", "PASSWORD")
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("EDGE_")
        and not any(marker in key.upper() for marker in secret_markers)
    }
    result = subprocess.run(
        [sys.executable, "-c", CODE],
        cwd=SERVER,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["routes"] > 20
    assert payload["ms"] < START_BUDGET_MS, payload
    # Te moduły ładują się leniwie: LangGraph przy pierwszej trasie,
    # pypdf/openpyxl przy pierwszym PDF/XLSX.
    assert payload["langgraph"] is False, payload
    assert payload["pypdf"] is False, payload
    assert payload["openpyxl"] is False, payload


def test_docker_healthcheck_and_bytecode_are_fast_start_ready():
    dockerfile = (SERVER / "Dockerfile").read_text(encoding="utf-8")
    assert "--interval=5s" in dockerfile
    assert "--start-period=30s" in dockerfile
    assert "python -m compileall -q app" in dockerfile
    compose = (SERVER.parent / "deploy" / "acer" / "docker-compose.versus.yml").read_text(
        encoding="utf-8"
    )
    assert "interval: 5s" in compose
    assert "start_period: 30s" in compose
