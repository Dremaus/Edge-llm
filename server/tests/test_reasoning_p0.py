"""P0: jawne wyłączanie reasoning, capability per model, budżet i filtrowanie.

Wszystkie testy używają atrapy klienta lub httpx.MockTransport. Żadnych
prawdziwych wywołań API, kluczy ani sekretów.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.nvidia import NvidiaClient
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage
from app.thinking import (
    DEFAULT_REASONING_MAX_TOKENS,
    REASONING_CAPABILITIES,
    apply_thinking,
    capability_for,
    is_reasoning_active,
    strip_reasoning_fields,
)

ULTRA = "nvidia/nemotron-3-ultra-550b-a55b"
SUPER = "nvidia/nemotron-3.5-super-vl-120b-a12b"
BOLT = "nvidia/nemotron-3.5-bolt-e4b"
LAGUNA = "poolside/laguna-xs-2.1"
SELECTOR_MODELS = (ULTRA, SUPER, BOLT, LAGUNA)


@pytest.mark.parametrize(
    ("model", "kind", "off", "short", "full"),
    [
        (ULTRA, "effort", "none", "medium", "high"),
        (SUPER, "effort", "none", "low", "high"),
        (BOLT, "bool", False, True, True),
        (LAGUNA, "bool", False, True, True),
    ],
)
def test_capability_registry_covers_every_selector_model(model, kind, off, short, full):
    capability = capability_for(model)
    assert capability is not None
    assert capability.kind == kind
    assert capability.levels == {"off": off, "short": short, "full": full}


@pytest.mark.parametrize("model", SELECTOR_MODELS)
def test_explicit_off_does_not_require_thinking_prefixes(model):
    out = apply_thinking("off", model, (), {})
    if model in (ULTRA, SUPER):
        assert out == {"reasoning_effort": "none"}
    else:
        assert out == {"chat_template_kwargs": {"enable_thinking": False}}


@pytest.mark.parametrize("model", SELECTOR_MODELS)
def test_every_selector_model_has_capability(model):
    assert REASONING_CAPABILITIES[model] is not None
    assert capability_for(model) is not None


def test_ultra_short_and_full_map_to_allowed_efforts_and_budget():
    short = apply_thinking("short", ULTRA, (), {}, reasoning_max_tokens=1024)
    assert short["reasoning_effort"] == "medium"
    assert short["reasoning_budget"] == 512
    assert short["max_tokens"] == 1500
    assert short["reasoning_budget"] < short["max_tokens"]

    full = apply_thinking("full", ULTRA, (), {}, reasoning_max_tokens=1024)
    assert full["reasoning_effort"] == "high"
    assert full["reasoning_budget"] == 1024
    assert full["max_tokens"] == 4096
    assert full["reasoning_budget"] < full["max_tokens"]


def test_budget_never_exceeds_max_tokens():
    out = apply_thinking("short", ULTRA, (), {"max_tokens": 200}, reasoning_max_tokens=1024)
    assert out["max_tokens"] == 200
    assert out["reasoning_budget"] == 64


def test_bool_merges_existing_chat_template_kwargs():
    out = apply_thinking(
        "full",
        BOLT,
        (),
        {"chat_template_kwargs": {"conversational_mode": True}, "temperature": 0.2},
    )
    assert out["chat_template_kwargs"] == {
        "conversational_mode": True,
        "enable_thinking": True,
    }
    assert out["temperature"] == 0.2


def test_unknown_model_is_untouched():
    assert apply_thinking("full", "hf.co/speakleash/Bielik", (), {"max_tokens": 10}) == {
        "max_tokens": 10
    }
    assert capability_for("hf.co/speakleash/Bielik") is None
    assert is_reasoning_active("short", "hf.co/speakleash/Bielik") is False


def test_reasoning_active_only_for_short_or_full():
    assert is_reasoning_active("off", ULTRA) is False
    assert is_reasoning_active("short", ULTRA) is True
    assert is_reasoning_active("full", SUPER) is True


def test_strip_reasoning_fields_recursively():
    payload = {
        "choices": [
            {
                "delta": {
                    "content": "OK",
                    "reasoning_content": "SECRET-1",
                    "reasoning": "SECRET-2",
                    "reasoning_details": [{"text": "SECRET-3"}],
                }
            }
        ],
        "reasoning_content": "SECRET-4",
    }
    cleaned = strip_reasoning_fields(payload)
    assert "SECRET" not in json.dumps(cleaned, ensure_ascii=False)
    assert cleaned["choices"][0]["delta"]["content"] == "OK"


def test_reasoning_max_tokens_default_and_env(monkeypatch):
    monkeypatch.delenv("EDGE_REASONING_MAX_TOKENS", raising=False)
    assert Settings().reasoning_max_tokens == DEFAULT_REASONING_MAX_TOKENS == 1024
    monkeypatch.setenv("EDGE_REASONING_MAX_TOKENS", "768")
    assert Settings().reasoning_max_tokens == 768


class ReasoningFakeLLM:
    def __init__(self, stream_chunks: list[bytes] | None = None, content: str = "OK") -> None:
        self.stream_chunks = stream_chunks or []
        self.content = content
        self.seen: list[tuple[str, list[dict[str, Any]], dict[str, Any]]] = []

    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        self.seen.append((model, messages, params))
        return self.content

    async def stream(self, model: str, messages: list[dict[str, Any]], **params: Any):
        self.seen.append((model, messages, params))
        for chunk in self.stream_chunks:
            yield chunk

    async def list_models(self) -> list[str]:
        return []


def make_app(llm: ReasoningFakeLLM, *, model: str = ULTRA, thinking: str = "short"):
    store = Storage()
    store.update_settings({"thinking": thinking})
    tokens = TokenStore()
    _, token = tokens.create("test")
    settings = Settings(
        provider="nvidia",
        main_model=model,
        router_model=model,
        alt_model=model,
        vision_model=model,
        code_model_enabled=False,
        thinking_models=(model,),
        reasoning_max_tokens=1024,
    )
    app = create_app(settings, llm, tokens, PairingManager(tokens), store)
    return TestClient(app), {"Authorization": f"Bearer {token}"}, store


def test_stream_drops_reasoning_even_when_it_contains_secret():
    chunks = [
        b'data: {"choices":[{"delta":{"reasoning_content":"SECRET-REASONING-123"}}]}\n\n',
        b'data: {"choices":[{"delta":{"reasoning":"SECRET-REASONING-456"}}]}\n\n',
        b'data: {"choices":[{"delta":{"reasoning_details":[{"text":"SECRET-REASONING-789"}]}}]}\n\n',
        b'data: {"choices":[{"delta":{"content":"OK"}}]}\n\n',
        b"data: [DONE]\n\n",
    ]
    client, headers, _ = make_app(ReasoningFakeLLM(chunks))
    with client.stream(
        "POST",
        "/v1/chat/completions",
        headers=headers,
        json={"model": ULTRA, "stream": True, "messages": [{"role": "user", "content": "Hej"}]},
    ) as response:
        body = b"".join(response.iter_bytes())
    assert response.status_code == 200
    assert b"SECRET-REASONING" not in body
    assert b'"reasoning_content"' not in body
    assert b'"reasoning"' not in body
    assert b'"reasoning_details"' not in body
    assert b"OK" in body
    assert b"reasoning_empty" not in body


def test_auto_uses_router_and_still_sends_explicit_off():
    chunks = [b'data: {"choices":[{"delta":{"content":"OK"}}]}\n\n', b"data: [DONE]\n\n"]
    llm = ReasoningFakeLLM(chunks, content="chat")
    client, headers, _ = make_app(llm, thinking="off")
    response = client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"model": "auto", "stream": True, "messages": [{"role": "user", "content": "Hej"}]},
    )
    assert response.status_code == 200
    assert llm.seen[-1][2]["reasoning_effort"] == "none"


def test_stream_only_reasoning_returns_clear_error_before_done():
    chunks = [
        b'data: {"choices":[{"delta":{"reasoning_content":"SECRET-ONLY"}}]}\n\n',
        b"data: [DONE]\n\n",
    ]
    client, headers, _ = make_app(ReasoningFakeLLM(chunks))
    with client.stream(
        "POST",
        "/v1/chat/completions",
        headers=headers,
        json={"model": ULTRA, "stream": True, "messages": [{"role": "user", "content": "Hej"}]},
    ) as response:
        body = b"".join(response.iter_bytes())
    assert response.status_code == 200
    assert b"SECRET-ONLY" not in body
    assert b"reasoning_empty" in body
    assert body.index(b"reasoning_empty") < body.index(b"[DONE]")


def test_non_stream_empty_content_after_reasoning_returns_422():
    llm = ReasoningFakeLLM(content="")
    client, headers, _ = make_app(llm)
    response = client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"model": ULTRA, "messages": [{"role": "user", "content": "Hej"}]},
    )
    assert response.status_code == 422
    data = response.json()
    assert data["code"] == "reasoning_empty"
    assert "rozumowanie" in data["error"]


def test_explicit_off_reaches_fake_provider_for_each_selector_model():
    for model in SELECTOR_MODELS:
        llm = ReasoningFakeLLM(content="OK")
        client, headers, _ = make_app(llm, model=model, thinking="off")
        response = client.post(
            "/v1/chat/completions",
            headers=headers,
            json={"model": model, "messages": [{"role": "user", "content": "Hej"}]},
        )
        assert response.status_code == 200
        params = llm.seen[-1][2]
        if model in (ULTRA, SUPER):
            assert params["reasoning_effort"] == "none"
        else:
            assert params["chat_template_kwargs"]["enable_thinking"] is False


@pytest.mark.asyncio
async def test_nvidia_complete_drops_reasoning_fields():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "OK",
                            "reasoning_content": "SECRET-NONSTREAM",
                        }
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
            },
        )

    llm = NvidiaClient(
        "https://nim.test/v1",
        "nvapi-test",
        transport=httpx.MockTransport(handler),
    )
    text, usage = await llm.complete_usage(ULTRA, [{"role": "user", "content": "Hej"}])
    assert text == "OK"
    assert usage["total_tokens"] == 3
    message = await llm.complete_message(ULTRA, [{"role": "user", "content": "Hej"}], [])
    assert message["content"] == "OK"
    assert "reasoning_content" not in message
