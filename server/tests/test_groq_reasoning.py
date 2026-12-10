"""Groq R1 za flagą: mapowanie, meta, model i reasoning przez atrapę."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.nvidia import NvidiaClient
from app.profiles import AppProfile, ProfileError
from app.providers import chat_model_providers
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage
from app.thinking import apply_thinking

ULTRA = "nvidia/nemotron-3-ultra-550b-a55b"
GROQ = "qwen/qwen3.8-27b"


def groq_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "provider": "nvidia",
        "main_model": ULTRA,
        "router_model": ULTRA,
        "alt_model": ULTRA,
        "vision_model": ULTRA,
        "code_model_enabled": False,
        "groq_reasoning_enabled": True,
        "groq_api_key": "dummy-groq-key",
        "groq_reasoning_model": GROQ,
        "thinking_models": (),
        "reasoning_max_tokens": 1024,
    }
    base.update(overrides)
    return Settings(**base)


class GroqFakeLLM:
    def __init__(self, content: str = "OK") -> None:
        self.content = content
        self.seen: list[tuple[str, list[dict[str, Any]], dict[str, Any]]] = []

    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        self.seen.append((model, messages, params))
        return self.content

    async def stream(self, model: str, messages: list[dict[str, Any]], **params: Any):
        self.seen.append((model, messages, params))
        yield b'data: {"choices":[{"delta":{"reasoning":"SECRET-GROQ-REASONING"}}]}\n\n'
        yield b'data: {"choices":[{"delta":{"content":"OK"}}]}\n\n'
        yield b"data: [DONE]\n\n"

    async def list_models(self) -> list[str]:
        return []


def make_client(
    llm: GroqFakeLLM | None = None,
    *,
    thinking: str = "short",
    settings: Settings | None = None,
):
    llm = llm or GroqFakeLLM()
    store = Storage()
    store.update_settings({"thinking": thinking})
    tokens = TokenStore()
    _, token = tokens.create("test")
    app = create_app(
        settings or groq_settings(),
        llm,
        tokens,
        PairingManager(tokens),
        store,
    )
    return TestClient(app), llm, {"Authorization": f"Bearer {token}"}, store


def test_groq_flag_defaults_off_and_needs_key():
    off = Settings(groq_reasoning_enabled=False, groq_api_key="dummy", groq_reasoning_model=GROQ)
    assert off.groq_reasoning_available is False
    assert GROQ not in off.allowed_models
    assert GROQ not in off.reasoning_models

    no_key = Settings(groq_reasoning_enabled=True, groq_api_key="", groq_reasoning_model=GROQ)
    assert no_key.groq_reasoning_available is False
    assert GROQ not in no_key.allowed_models
    assert GROQ not in no_key.reasoning_models

    on = groq_settings()
    assert on.groq_reasoning_available is True
    assert GROQ in on.allowed_models
    assert GROQ in on.reasoning_models


def test_chat_model_providers_adds_groq_only_when_available():
    profiles: dict[str, AppProfile] = {}
    assert chat_model_providers(
        Settings(groq_reasoning_enabled=False, groq_api_key="dummy"), profiles
    ) == {}
    assert chat_model_providers(groq_settings(), profiles)[GROQ] == "groq"


def test_chat_model_providers_rejects_conflict_with_profile():
    profile = AppProfile(
        key="app",
        name="App",
        system="test",
        models=(GROQ,),
        provider="nvidia",
    )
    with pytest.raises(ProfileError):
        chat_model_providers(groq_settings(), {"app": profile})


def test_groq_capability_uses_effort_and_separate_reasoning_format():
    short = apply_thinking("short", GROQ, (), {})
    assert short["reasoning_effort"] == "low"
    assert short["reasoning_format"] == "parsed"
    assert short["max_tokens"] == 2048

    full = apply_thinking("full", GROQ, (), {})
    assert full["reasoning_effort"] == "high"
    assert full["reasoning_format"] == "parsed"

    off = apply_thinking("off", GROQ, (), {})
    assert off["reasoning_effort"] == "none"
    assert "reasoning_format" not in off

    capped = apply_thinking("full", GROQ, (), {"max_tokens": 512})
    assert capped["max_tokens"] == 512


def test_meta_and_models_expose_groq_only_with_flag_and_key():
    client, _, headers, _ = make_client()
    meta = client.get("/v1/meta", headers=headers).json()
    assert meta["models"]["groq"] == GROQ
    assert GROQ in meta["thinking_models"]
    listed = client.get("/v1/models", headers=headers).json()["data"]
    assert GROQ in {item["id"] for item in listed}


def test_meta_and_models_hide_groq_when_flag_off():
    settings = groq_settings(groq_reasoning_enabled=False)
    client, _, headers, _ = make_client(settings=settings)
    meta = client.get("/v1/meta", headers=headers).json()
    assert meta["models"]["groq"] is None
    assert GROQ not in meta["thinking_models"]
    listed = client.get("/v1/models", headers=headers).json()["data"]
    assert GROQ not in {item["id"] for item in listed}


def test_groq_chat_sends_params_and_drops_reasoning_from_stream():
    client, llm, headers, _ = make_client(thinking="short")
    with client.stream(
        "POST",
        "/v1/chat/completions",
        headers=headers,
        json={
            "model": GROQ,
            "stream": True,
            "messages": [{"role": "user", "content": "Hej"}],
        },
    ) as response:
        body = b"".join(response.iter_bytes())

    assert response.status_code == 200
    assert b"SECRET-GROQ-REASONING" not in body
    assert b'"reasoning"' not in body
    assert b"OK" in body
    params = llm.seen[-1][2]
    assert params["reasoning_effort"] == "low"
    assert params["reasoning_format"] == "parsed"
    assert params["max_tokens"] == 2048


@pytest.mark.asyncio
async def test_groq_non_stream_drops_reasoning_field():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "OK",
                            "reasoning": "SECRET-GROQ-NONSTREAM",
                        }
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
            },
        )

    client = NvidiaClient(
        "https://api.groq.com/openai/v1",
        "dummy-groq-key",
        transport=httpx.MockTransport(handler),
        provider_label="Groq",
    )
    text, usage = await client.complete_usage(GROQ, [{"role": "user", "content": "Hej"}])
    assert text == "OK"
    assert "SECRET" not in text
    assert usage["total_tokens"] == 3
