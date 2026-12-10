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
from app.public_demo import (
    MAX_DEMO_BODY_BYTES,
    PUBLIC_DEMO_ERROR,
    PUBLIC_DEMO_SYSTEM,
    PublicDemoLimiter,
    resolve_client_ip,
)
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "app" / "web"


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
        "public_demo_global_rpm": 5,
        "public_demo_tokens_per_min": 1500,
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


def test_demo_static_is_unchanged_and_only_api_is_hidden_when_flag_off(
    tmp_path: Path,
) -> None:
    client, llm, _, _ = make_app(tmp_path, public_demo_enabled=False)

    page = client.get("/demo/")
    assert page.status_code == 200
    assert page.text.replace("\r\n", "\n") == (
        WEB / "demo" / "index.html"
    ).read_text(encoding="utf-8")
    assert "Demo - odpowiedzi przygotowane" in page.text
    assert client.get("/demo/demo.js").text.replace("\r\n", "\n") == (
        WEB / "demo" / "demo.js"
    ).read_text(encoding="utf-8")
    assert client.get("/demo/demo.css").status_code == 200
    assert "connect-src 'none'" in page.headers["Content-Security-Policy"]
    assert "./demo.js" in page.text
    assert "/app.js" not in page.text
    assert "/v1/" not in page.text
    assert "style=" not in page.text.lower()
    assert "<style" not in page.text.lower()
    script = client.get("/demo/demo.js")
    assert "fetch(" not in script.text
    assert "XMLHttpRequest" not in script.text
    assert "WebSocket" not in script.text
    assert "/v1/" not in script.text
    main = client.get("/")
    assert "/demo/demo.js" not in main.text
    assert client.get("/demo/chat").status_code == 404
    assert client.post("/v1/demo/chat", json={"message": "Cześć"}).status_code == 404
    assert client.get("/health").status_code == 200
    assert client.get("/v1/models").status_code == 401
    assert llm.seen == []


def test_public_demo_assets_are_not_static_mounted(tmp_path: Path) -> None:
    client, _, _, _ = make_app(tmp_path, public_demo_enabled=False)

    assert client.get("/public_demo/index.html").status_code == 404
    assert client.get("/public_demo/app.js").status_code == 404


def test_demo_chat_page_is_separate_and_static_demo_stays(tmp_path: Path) -> None:
    client, _, _, _ = make_app(tmp_path)

    page = client.get("/demo/chat")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert "Publiczne demo" in page.text
    assert "Nie podawaj danych osobowych" in page.text
    assert "width=device-width" in page.text
    assert "connect-src 'self'" in page.headers["Content-Security-Policy"]
    assert client.get("/demo/").status_code == 200
    assert "Demo - odpowiedzi przygotowane" in client.get("/demo/").text

    css = client.get("/demo/chat/app.css")
    assert css.status_code == 200
    assert "@media (max-width: 420px)" in css.text

    script = client.get("/demo/chat/app.js")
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


def test_demo_invalid_request_does_not_consume_rate_limit(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        public_demo_rate_per_min=1,
        public_demo_burst=1,
        public_demo_daily_calls=100,
    )

    invalid = client.post("/v1/demo/chat", json={"tools": []})
    valid = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert invalid.status_code == 400
    assert valid.status_code == 200


def test_demo_rejects_wrong_content_type(tmp_path: Path) -> None:
    client, llm, _, _ = make_app(tmp_path)

    response = client.post(
        "/v1/demo/chat",
        content=b'{"message":"x"}',
        headers={"Content-Type": "text/plain"},
    )

    assert response.status_code == 415
    assert llm.seen == []


def test_demo_rejects_body_over_8kb_before_reading(tmp_path: Path) -> None:
    client, llm, _, _ = make_app(tmp_path)
    body = b'{"message":"' + b"x" * (MAX_DEMO_BODY_BYTES + 1000) + b'"}'

    response = client.post(
        "/v1/demo/chat",
        content=body,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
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


def test_demo_global_rpm_limit_has_retry_after(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        public_demo_rate_per_min=100,
        public_demo_burst=10,
        public_demo_global_rpm=1,
        public_demo_daily_calls=100,
    )

    first = client.post("/v1/demo/chat", json={"message": "Cześć"})
    second = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) >= 1


def test_demo_ignores_xff_from_untrusted_peer(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        public_demo_rate_per_min=1,
        public_demo_burst=1,
        public_demo_daily_calls=100,
        trusted_proxies=(),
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


def test_demo_uses_xff_only_from_trusted_proxy(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        public_demo_rate_per_min=1,
        public_demo_burst=1,
        public_demo_global_rpm=5,
        public_demo_daily_calls=100,
        trusted_proxies=("testclient",),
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
    third = client.post(
        "/v1/demo/chat",
        json={"message": "Cześć"},
        headers={"X-Forwarded-For": "203.0.113.1"},
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429


def test_resolve_client_ip_prefers_cf_and_rightmost_untrusted_hop() -> None:
    trusted = ("10.0.0.1", "10.0.0.2")

    assert (
        resolve_client_ip("10.0.0.1", "203.0.113.9", "1.2.3.4", trusted)
        == "203.0.113.9"
    )
    assert (
        resolve_client_ip(
            "10.0.0.1", "", "1.2.3.4, 10.0.0.2, 203.0.113.7", trusted
        )
        == "203.0.113.7"
    )
    assert resolve_client_ip("10.0.0.1", "", "1.2.3.4", trusted) == "1.2.3.4"
    # Niezaufany peer nie może ustawić CF-Connecting-IP ani XFF.
    assert (
        resolve_client_ip("198.51.100.1", "203.0.113.9", "1.2.3.4", trusted)
        == "198.51.100.1"
    )


def test_demo_cf_connecting_ip_wins_over_spoofed_xff(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        public_demo_rate_per_min=1,
        public_demo_burst=1,
        public_demo_daily_calls=100,
        trusted_proxies=("testclient",),
    )

    first = client.post(
        "/v1/demo/chat",
        json={"message": "Cześć"},
        headers={
            "CF-Connecting-IP": "203.0.113.50",
            "X-Forwarded-For": "1.1.1.1",
        },
    )
    second = client.post(
        "/v1/demo/chat",
        json={"message": "Cześć"},
        headers={
            "CF-Connecting-IP": "203.0.113.50",
            "X-Forwarded-For": "2.2.2.2",
        },
    )

    assert first.status_code == 200
    assert second.status_code == 429


def test_demo_spoofed_left_xff_does_not_bypass_per_ip_limit(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        public_demo_rate_per_min=1,
        public_demo_burst=1,
        public_demo_daily_calls=100,
        trusted_proxies=("testclient",),
    )

    first = client.post(
        "/v1/demo/chat",
        json={"message": "Cześć"},
        headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.7"},
    )
    second = client.post(
        "/v1/demo/chat",
        json={"message": "Cześć"},
        headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.7"},
    )

    assert first.status_code == 200
    assert second.status_code == 429


def test_public_demo_global_caps_and_tpm_reservation() -> None:
    clock = [1000.0]
    limiter = PublicDemoLimiter(
        rate_per_min=100,
        burst=10,
        daily_calls=1000,
        global_rpm=50,
        tokens_per_min=100,
        clock=lambda: clock[0],
    )

    # global_rpm jest twardo ograniczony do 5
    assert [limiter.check("ip")[0] for _ in range(5)] == [True] * 5
    assert limiter.check("ip")[0] is False

    ok, _, first = limiter.reserve_tokens(60)
    assert ok
    ok, _, second = limiter.reserve_tokens(60)
    assert not ok and second is None
    limiter.settle(first, 10)
    ok, _, third = limiter.reserve_tokens(60)
    assert ok
    limiter.settle(third, 0)


def test_public_demo_bucket_lru_is_bounded() -> None:
    limiter = PublicDemoLimiter(
        rate_per_min=100,
        burst=10,
        daily_calls=1000,
        global_rpm=5,
        tokens_per_min=1500,
        max_buckets=3,
    )

    for key in ("a", "b", "c"):
        assert limiter.check(key)[0]
    assert limiter.check("a")[0]  # odświeża "a"
    assert limiter.check("d")[0]  # evict LRU "b"
    assert limiter.bucket_count == 3
    assert "a" in limiter._buckets
    assert "b" not in limiter._buckets


def test_demo_timeout_returns_public_message(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        llm=FakeLLM(delay=0.2),
        public_demo_timeout_s=0.01,
    )

    response = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert response.status_code == 504
    assert response.json()["error"] == PUBLIC_DEMO_ERROR


def test_demo_timeout_keeps_tpm_reservation(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        llm=FakeLLM(delay=0.2),
        public_demo_timeout_s=0.01,
        public_demo_tokens_per_min=300,
        public_demo_max_tokens=100,
        public_demo_rate_per_min=100,
        public_demo_burst=10,
        public_demo_daily_calls=100,
    )

    first = client.post("/v1/demo/chat", json={"message": "Cześć"})
    second = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert first.status_code == 504
    assert second.status_code == 429


def test_demo_upstream_error_keeps_tpm_reservation(tmp_path: Path) -> None:
    client, _, _, _ = make_app(
        tmp_path,
        llm=FakeLLM(error=NvidiaError("tajny szczegół", 500, False)),
        public_demo_tokens_per_min=300,
        public_demo_max_tokens=100,
        public_demo_rate_per_min=100,
        public_demo_burst=10,
        public_demo_daily_calls=100,
    )

    first = client.post("/v1/demo/chat", json={"message": "Cześć"})
    second = client.post("/v1/demo/chat", json={"message": "Cześć"})

    assert first.status_code == 503
    assert second.status_code == 429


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
