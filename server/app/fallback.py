"""Fallback modeli: gdy wyspecjalizowany model NIM odrzuci zapytanie,
ponawiamy je na modelu głównym. Nie ukrywamy błędów po rozpoczęciu strumienia.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

from .llm import LLMClient
from .nvidia import NvidiaError

log = logging.getLogger("edge.fallback")

RETRY_ON = {400, 404, 408, 409, 422, 425, 429, 500, 502, 503, 504}


class ModelFallback:
    def __init__(self, primary: LLMClient, mapping: dict[str, str]) -> None:
        self._primary = primary
        self._mapping = {k: v for k, v in mapping.items() if k and v and k != v}

    def _target(self, model: str, exc: NvidiaError) -> str | None:
        if exc.status_code not in RETRY_ON:
            return None
        return self._mapping.get(model)

    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        try:
            return await self._primary.complete(model, messages, **params)
        except NvidiaError as exc:
            target = self._target(model, exc)
            if target is None:
                raise
            log.warning("model %s rejected; retry on %s", model, target)
            return await self._primary.complete(target, messages, **params)

    async def complete_usage(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> tuple[str, dict[str, Any]]:
        getter = getattr(self._primary, "complete_usage", None)
        if getter is None:
            return await self.complete(model, messages, **params), {}
        try:
            return await getter(model, messages, **params)
        except NvidiaError as exc:
            target = self._target(model, exc)
            if target is None:
                raise
            log.warning("model %s rejected; retry on %s", model, target)
            return await getter(target, messages, **params)

    async def complete_message(
        self, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        try:
            return await self._primary.complete_message(model, messages, tools)
        except NvidiaError as exc:
            target = self._target(model, exc)
            if target is None:
                raise
            log.warning("model %s rejected; retry on %s", model, target)
            return await self._primary.complete_message(target, messages, tools)

    async def stream(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> AsyncIterator[bytes]:
        started = False
        try:
            async for chunk in self._primary.stream(model, messages, **params):
                started = True
                yield chunk
            return
        except NvidiaError as exc:
            target = self._target(model, exc)
            if started or target is None:
                raise
            log.warning("model %s rejected; retry stream on %s", model, target)
        async for chunk in self._primary.stream(target, messages, **params):
            yield chunk

    async def list_models(self) -> list[str]:
        return await self._primary.list_models()

    async def loaded_models(self) -> list[str]:
        getter = getattr(self._primary, "loaded_models", None)
        if getter is None:
            return []
        return await getter()
