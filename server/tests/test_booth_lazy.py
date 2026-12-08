"""Leniwe ładowanie korpusu: /ready nie czeka, health raportuje stan."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.booth import BoothCorpus
from app.booth_lazy import LazyBoothCorpus
from app.config import Settings
from app.main import create_app
from app.profiles import AppProfile, ProfileStore
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage

FIXTURE = Path(__file__).parent / "fixtures" / "booth-corpus"


def booth_profile() -> AppProfile:
    return AppProfile(
        key="epapug-booth",
        name="ePapug budka",
        system="Odpowiadaj krótko.",
        models=("bielik",),
        provider="local",
        booth=True,
        booth_limit=3,
        booth_min_score=0.0,
    )


def settings_for(corpus: Path) -> Settings:
    return Settings(
        provider="nvidia",
        nvidia_api_key="test",
        main_model="bielik",
        router_model="bielik",
        vision_model="bielik",
        booth_corpus_dir=str(corpus),
        booth_answer_mode="extractive",
        booth_hmac_secret="",
    )


def make_app(tmp_path: Path, corpus: Path):
    profiles_path = tmp_path / "profiles.json"
    profiles_path.write_text(
        json.dumps(
            {
                "apps": {
                    "epapug-booth": {
                        "name": "ePapug budka",
                        "system": "Odpowiadaj krótko.",
                        "models": ["bielik"],
                        "provider": "local",
                        "scopes": ["booth"],
                        "booth": True,
                        "booth_limit": 3,
                        "booth_min_score": 0.0,
                        "max_tokens": 400,
                        "temperature": 0.0,
                        "redact": True,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    tokens = TokenStore()
    _, secret = tokens.create_service("epapug-booth", "Budka", ["booth"])
    app = create_app(
        settings_for(corpus),
        tokens=tokens,
        pairing=PairingManager(tokens),
        store=Storage(),
        profiles=ProfileStore(profiles_path),
    )
    return TestClient(app), {"Authorization": f"Bearer {secret}"}


def write_large_corpus(root: Path, acts: int = 400) -> None:
    acts_dir = root / "acts"
    acts_dir.mkdir(parents=True)
    article = (
        "Kto zabiera w celu przywłaszczenia cudzą rzecz ruchomą, "
        "podlega karze pozbawienia wolności od 3 miesięcy do lat 5."
    )
    for index in range(acts):
        slug = f"akt-{index:04d}"
        (acts_dir / f"{slug}.json").write_text(
            json.dumps(
                {
                    "slug": slug,
                    "shortTitle": f"Ustawa testowa {index}",
                    "validFrom": "2026-09-27",
                    "articles": [
                        {
                            "id": f"{slug}-art-1",
                            "number": "1",
                            "text": article,
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )


def test_corpus_loads_once_for_concurrent_requests(monkeypatch):
    corpus = BoothCorpus.load(FIXTURE)
    calls = 0
    calls_lock = threading.Lock()
    real_load = BoothCorpus.load

    def slow_load(cls, directory):
        nonlocal calls
        with calls_lock:
            calls += 1
        time.sleep(0.2)
        return real_load(directory)

    monkeypatch.setattr(BoothCorpus, "load", classmethod(slow_load))
    loader = LazyBoothCorpus(str(FIXTURE), settings_for(FIXTURE), booth_profile(), None)

    with ThreadPoolExecutor(max_workers=8) as pool:
        services = list(pool.map(lambda _: loader.booth_service(), range(8)))

    assert calls == 1
    assert loader.state == "ready"
    assert all(service is services[0] for service in services)


def test_large_corpus_does_not_delay_ready_and_first_lookup_works(
    tmp_path, monkeypatch
):
    corpus = tmp_path / "large-corpus"
    write_large_corpus(corpus)
    real_load = BoothCorpus.load

    def slow_load(cls, directory):
        time.sleep(1.0)
        return real_load(directory)

    monkeypatch.setattr(BoothCorpus, "load", classmethod(slow_load))
    client, headers = make_app(tmp_path, corpus)

    started = time.perf_counter()
    ready = client.get("/ready")
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert ready.status_code == 200
    assert elapsed_ms < 1000, elapsed_ms

    health = client.get("/v1/booth/health")
    assert health.status_code == 200
    assert health.json()["corpus"] in {"loading", "ready"}
    assert str(corpus) not in health.text

    deadline = time.time() + 8
    while health.json()["corpus"] != "ready" and time.time() < deadline:
        time.sleep(0.05)
        health = client.get("/v1/booth/health")
    assert health.json() == {"status": "ok", "service": "booth", "corpus": "ready"}

    lookup = client.post(
        "/v1/booth/lookup",
        headers={**headers, "Content-Type": "application/json"},
        content=json.dumps(
            {"callId": "lazy-1", "transcript": "kradzież z włamaniem"}
        ).encode("utf-8"),
    )
    assert lookup.status_code == 200
    assert "outcome" in lookup.json()


def test_health_reports_error_without_path(tmp_path):
    missing = tmp_path / "missing-corpus"
    client, headers = make_app(tmp_path, missing)

    deadline = time.time() + 5
    health = client.get("/v1/booth/health")
    while health.json()["corpus"] != "error" and time.time() < deadline:
        time.sleep(0.05)
        health = client.get("/v1/booth/health")

    assert health.json() == {"status": "ok", "service": "booth", "corpus": "error"}
    assert str(missing) not in health.text
    lookup = client.post(
        "/v1/booth/lookup",
        headers={**headers, "Content-Type": "application/json"},
        content=json.dumps({"callId": "lazy-error", "transcript": "kradzież"}).encode(
            "utf-8"
        ),
    )
    assert lookup.status_code == 503
