from __future__ import annotations

import json

import httpx
import pytest

from app.config import Settings
from app.fallback import ModelFallback
from app.nvidia import NvidiaClient, NvidiaError, NvidiaTimeout


def client_with(handler, **kwargs):
    transport = httpx.MockTransport(handler)
    return NvidiaClient("https://nim.test/v1", "nvapi-test", transport=transport, **kwargs)


@pytest.mark.asyncio
async def test_complete_sends_openai_payload_and_key():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "main",
                "choices": [{"message": {"role": "assistant", "content": "Gotowe."}}],
            },
        )

    llm = client_with(handler)
    text = await llm.complete("main", [{"role": "user", "content": "Hej"}], temperature=0.2)
    assert text == "Gotowe."
    assert seen["url"] == "https://nim.test/v1/chat/completions"
    assert seen["auth"] == "Bearer nvapi-test"
    assert seen["body"]["model"] == "main"
    assert seen["body"]["stream"] is False
    assert seen["body"]["temperature"] == 0.2


@pytest.mark.asyncio
async def test_stream_passthrough_and_stream_flag():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["accept"] = request.headers.get("accept")
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=b'data: {"choices":[{"delta":{"content":"Cze"}}]}\n\ndata: [DONE]\n\n',
        )

    chunks = [chunk async for chunk in client_with(handler).stream("main", [{"role": "user", "content": "Hej"}])]
    assert b"Cze" in b"".join(chunks)
    assert seen["body"]["stream"] is True
    assert seen["body"]["stream_options"] == {"include_usage": True}
    assert seen["accept"] == "text/event-stream"


@pytest.mark.asyncio
async def test_retry_on_429_then_success(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"detail": "limit"})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "OK"}}]},
        )

    llm = client_with(handler, max_retries=1)

    async def no_sleep(*_args, **_kwargs):
        return None

    monkeypatch.setattr(llm, "_sleep_before_retry", no_sleep)
    assert await llm.complete("main", [{"role": "user", "content": "Hej"}]) == "OK"
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_auth_error_is_not_retried():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(401, json={"detail": "invalid key"})

    with pytest.raises(NvidiaError) as error:
        await client_with(handler).complete("main", [{"role": "user", "content": "Hej"}])
    assert error.value.status_code == 401
    assert "Klucz NVIDIA" in str(error.value)
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_list_models_returns_ids():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"id": "a"}, {"id": "b"}]})

    assert await client_with(handler).list_models() == ["a", "b"]


def test_nvidia_is_default_when_key_present(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.delenv("EDGE_PROVIDER", raising=False)
    settings = Settings()
    assert settings.provider == "nvidia"
    assert settings.main_model == "nvidia/nemotron-3-ultra-550b-a55b"
    assert settings.vision_model == "nvidia/nemotron-3.5-super-vl-120b-a12b"
    assert settings.code_model_enabled is True
    assert "poolside/laguna-xs-2.1" in settings.allowed_models


def test_ollama_stays_default_without_key(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("EDGE_PROVIDER", raising=False)
    settings = Settings()
    assert settings.provider == "ollama"
    assert settings.main_model == "qwen3.5:4b"
    assert settings.code_model_enabled is False


class FakePrimary:
    def __init__(self, fail_status=None, fail_after=False):
        self.calls = []
        self.fail_status = fail_status
        self.fail_after = fail_after

    async def complete(self, model, messages, **params):
        self.calls.append(model)
        if model == "code" and self.fail_status:
            raise NvidiaError("model missing", self.fail_status)
        return "OK"

    async def stream(self, model, messages, **params):
        self.calls.append(model)
        if model == "code" and self.fail_status and not self.fail_after:
            raise NvidiaError("model missing", self.fail_status)
        yield b'data: {"choices":[{"delta":{"content":"A"}}]}\n\n'
        if model == "code" and self.fail_status and self.fail_after:
            raise NvidiaError("stream broke", self.fail_status)

    async def list_models(self):
        return ["a"]


@pytest.mark.asyncio
async def test_fallback_complete_retries_code_on_main():
    primary = FakePrimary(fail_status=404)
    llm = ModelFallback(primary, {"code": "main"})
    assert await llm.complete("code", [{"role": "user", "content": "x"}]) == "OK"
    assert primary.calls == ["code", "main"]


@pytest.mark.asyncio
async def test_fallback_stream_retries_before_first_byte():
    primary = FakePrimary(fail_status=404)
    llm = ModelFallback(primary, {"code": "main"})
    chunks = [chunk async for chunk in llm.stream("code", [{"role": "user", "content": "x"}])]
    assert b"A" in b"".join(chunks)
    assert primary.calls == ["code", "main"]


@pytest.mark.asyncio
async def test_fallback_stream_does_not_retry_after_start():
    primary = FakePrimary(fail_status=404, fail_after=True)
    llm = ModelFallback(primary, {"code": "main"})
    with pytest.raises(NvidiaError):
        [chunk async for chunk in llm.stream("code", [{"role": "user", "content": "x"}])]
    assert primary.calls == ["code"]


@pytest.mark.asyncio
async def test_fallback_does_not_retry_auth_error():
    primary = FakePrimary(fail_status=401)
    llm = ModelFallback(primary, {"code": "main"})
    with pytest.raises(NvidiaError):
        await llm.complete("code", [{"role": "user", "content": "x"}])
    assert primary.calls == ["code"]

@pytest.mark.asyncio
async def test_timeout_is_reported_as_nvidia_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timeout", request=request)

    llm = client_with(handler, max_retries=0)
    with pytest.raises(NvidiaTimeout):
        await llm.complete("main", [{"role": "user", "content": "Hej"}])
