"""Publiczne demo: flaga, brak tokenu, limity, brak zapisu, strona 375 px."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.nvidia import NvidiaError
from app.profiles import ProfileStore
from app.public_demo import PUBLIC_DEMO_ERROR, PUBLIC_DEMO_SYSTEM
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage


class FakeLLM:
    def __init__(
        self,
        reply: str = "Odpowiedź demo",
        delay: float = 0.0,
        error: Exception | None = None,
    ) -> None:
        self.reply = reply
        self.delay = delay
        self.error = error
        self.seen: list[tuple[str, list[dict[str, Any]], dict[str, Any]]] = []

    async def complete(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> str:
        self.seen.append((model, messages, params))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return self.reply

    async def complete_usage(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ):
        return await self.complete(model, messages, **params), {}

    def stream(self, model: str, messages: list[dict[str, Any]], **params: Any):
        yield b"data: [DONE]\n\n"

    async def list_models(self) -> list[str]:
        return []


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "provider": "ollama",
        "main_model": "demo",
        "router_model": "demo",
        "tokens_file": str(tmp_path / "tokens.json"),
        "db_file": str(tmp_path / "edge.db"),
        "pairing_file": str(tmp_path / "pairing.json"),
        "files_dir": str(tmp_path / "files"),
        "app_profiles_file": str(tmp_path / "profiles.json"),
        "public_demo_enabled": True,
        "public_demo_model": "qwen/qwen3.8-27b",
        "public_demo_rate_per_min": 100,
        "public_demo_burst": 10,
        "public_demo_daily_calls": 100,
        "public_demo_max_chars": 500,
        "public_demo_max_messages": 6,
        "public_demo_timeout_s": 2,
    }
    base.update(overrides)
    return Settings(**base)


def make_app(
    tmp_path: Path, llm: FakeLLM | None = None, **overrides: Any
) -> tuple[TestClient, FakeLLM, Settings, Storage]:
    settings = make_settings(tmp_path, **overrides)
    fake = llm or FakeLLM()
    tokens = TokenStore(settings.tokens_file)
    store = Storage(settings.db_file, settings.language)
    app = create_app(
        settings,
        fake,
        tokens,
        PairingManager(tokens, settings.pairing_file),
        store,
        profiles=ProfileStore(settings.app_profiles_file),
    )
    return TestClient(app), fake, settings, store


def test_demo_routes_are_404_when_flag_is_off(tmp_path: Path) -> None:
    client, llm, _, _ = make_app(tmp_path, public_demo_enabled=False)

    assert client.get("/demo").status_code == 404
    assert client.get("/demo/app.js").status_code == 404
    assert client.post("/v1/demo/chat", json={"message": "Cześć"}).status_code == 404
    assert client.get("/health").status_code == 200
    assert client.get("/v1/models").status_code == 401
    assert llm.seen == []


def test_demo_page_is_simple_and_has_fallback_for_mobile(tmp_path: Path) -> None:
    client, _, _, _ = make_app(tmp_path)

    page = client.get("/demo")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert "Publiczne demo" in page.text
    assert "Nie podawaj danych osobowych" in page.text
    assert "width=device-width" in page.text

    css = client.get("/demo/app.css")
    assert css.status_code == 200
    assert "@media (max-width: 420px)" in css.text

    script = client.get("/demo/app.js")
    assert script.status_code == 200
    assert PUBLIC_DEMO_ERROR in script.text
    assert "localStorage" not in script.text


def test_demo_chat_works_without_token_and_uses_one_fixed_model(tmp_path: Path) -> None:
    client, llm, settings, _ = make_app(tmp_path)

    response = client.post(
        "/v1/demo/chat",
        json={"messages": [{"role": "user", "content": "Czym jest edge computing?"}]},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["demo"] is True
    assert data["reply"] == "Odpowiedź demo"
    assert len(llm.seen) == 1
    model, messages, params = llm.seen[0]
    assert model == settings.public_demo_model
    assert messages[0] == {"role": "system", "content": PUBLIC_DEMO_SYSTEM}
    assert messages[-1]["content"] == "Czym jest edge computing?"
    assert "tools" not in params


@pytest.mark.parametrize(
    "body",
    [
        {"message": "x", "tools": []},
        {"message": "x", "files": []},
        {"message": "x", "model": "inny"},
        {"messages": [{"role": "system", "content": "x"}]},
        {"messages": [{"role": "user", "content": "x", "tools": []}]},
    ],
)
def test_demo_rejects_tools_files_and_model_choice(
    tmp_path: Path, body: dict[str, Any]
) -> None:
    client, llm, _, _ = make_app(tmp_path)

    response = client.post("/v1/demo/chat", json=body)

    assert response.status_code == 400
    assert llm.seen == []


def test_demo_invalid_model_is_unavailable(tmp_path: Path) -> None:
    client, llm, _, _ = make_app(tmp_path, public_demo_model="gpt-4")

    response = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert response.status_code == 503
    assert response.json()["error"] == PUBLIC_DEMO_ERROR
    assert llm.seen == []


def test_demo_rate_limit_per_ip_has_retry_after(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        public_demo_rate_per_min=1,
        public_demo_burst=1,
        public_demo_daily_calls=100,
    )

    first = client.post("/v1/demo/chat", json={"message": "Cześć"})
    second = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) >= 1
    assert second.json()["error"] == PUBLIC_DEMO_ERROR


def test_demo_global_daily_limit_has_retry_after(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        public_demo_rate_per_min=100,
        public_demo_burst=10,
        public_demo_daily_calls=1,
    )

    first = client.post(
        "/v1/demo/chat",
        json={"message": "Cześć"},
        headers={"X-Forwarded-For": "203.0.113.1"},
    )
    second = client.post(
        "/v1/demo/chat",
        json={"message": "Cześć"},
        headers={"X-Forwarded-For": "203.0.113.2"},
    )

    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) >= 1
    assert second.json()["error"] == PUBLIC_DEMO_ERROR


def test_demo_timeout_returns_public_message(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        llm=FakeLLM(delay=0.2),
        public_demo_timeout_s=0.01,
    )

    response = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert response.status_code == 504
    assert response.json()["error"] == PUBLIC_DEMO_ERROR


def test_demo_upstream_error_returns_public_message(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        llm=FakeLLM(error=NvidiaError("tajny szczegół", 500, False)),
    )

    response = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert response.status_code == 503
    assert response.json()["error"] == PUBLIC_DEMO_ERROR
    assert "tajny szczegół" not in response.text


def test_demo_does_not_write_disk_or_log_content(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client, _, settings, _ = make_app(tmp_path)
    before = {
        str(path.relative_to(tmp_path)): (path.stat().st_size, path.stat().st_mtime_ns)
        for path in tmp_path.rglob("*")
        if path.is_file()
    }
    secret = "Unikalne pytanie 987654321"

    with caplog.at_level(logging.INFO, logger="edge.api"):
        response = client.post("/v1/demo/chat", json={"message": secret})

    assert response.status_code == 200
    after = {
        str(path.relative_to(tmp_path)): (path.stat().st_size, path.stat().st_mtime_ns)
        for path in tmp_path.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert secret not in caplog.text
    assert "Odpowiedź demo" not in caplog.text

    with sqlite3.connect(f"file:{settings.db_file}?mode=ro", uri=True) as db:
        for table in ("conversations", "messages", "usage_log"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
