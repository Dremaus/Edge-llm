"""Klient Ollamy przez API zgodne z OpenAI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, Protocol

import httpx

from .thinking import strip_reasoning_fields


class LLMClient(Protocol):
    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str: ...

    def stream(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> AsyncIterator[bytes]: ...

    async def list_models(self) -> list[str]: ...


class OllamaClient:
    def __init__(self, base_url: str, timeout_s: float = 300.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_s, connect=10.0)

    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        payload = {"model": model, "messages": messages, "stream": False, **params}
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(f"{self._base_url}/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"] or ""

    async def complete_message(
        self, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Pełna wiadomość asystenta, łącznie z ewentualnymi wywołaniami narzędzi."""
        payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
        if tools:
            payload["tools"] = tools
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(f"{self._base_url}/chat/completions", json=payload)
            resp.raise_for_status()
            return strip_reasoning_fields(resp.json()["choices"][0]["message"])

    async def stream(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> AsyncIterator[bytes]:
        """Przekazuje surowe zdarzenia SSE z Ollamy bez zmian."""
        payload = {"model": model, "messages": messages, "stream": True, **params}
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream(
                "POST", f"{self._base_url}/chat/completions", json=payload
            ) as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes():
                    yield chunk

    async def list_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(f"{self._base_url}/models")
            resp.raise_for_status()
            return [m["id"] for m in resp.json().get("data", [])]

    async def loaded_models(self) -> list[str]:
        """Modele aktualnie załadowane do pamięci (natywne API Ollamy: /api/ps)."""
        native = self._base_url.removesuffix("/v1")
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
            resp = await client.get(f"{native}/api/ps")
            resp.raise_for_status()
            return [m["name"] for m in resp.json().get("models", [])]
