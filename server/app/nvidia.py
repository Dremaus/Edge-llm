"""Klient NVIDIA NIM (hosted, API zgodne z OpenAI).

Różnice względem Ollamy, które obsługujemy tutaj:
- klucz API jest wymagany i nigdy nie trafia do logów,
- 429 i 5xx ponawiamy z wykładniczym opóźnieniem (tylko przed pierwszym bajtem
  strumienia, żeby nie zdublować odpowiedzi),
- błędy upstream mapujemy na `NvidiaError`, a warstwa HTTP zwraca 502/429,
- nie zakładamy, że każdy model wspiera narzędzia — wywołujący decyduje.

API NIM: https://integrate.api.nvidia.com/v1
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .thinking import strip_reasoning_fields

log = logging.getLogger("edge.nvidia")

RETRYABLE = {408, 409, 425, 429, 500, 502, 503, 504}


class NvidiaError(RuntimeError):
    """Błąd dostawcy modeli. `message` jest bezpieczny do pokazania klientowi."""

    def __init__(self, message: str, status_code: int = 502, retryable: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class NvidiaTimeout(NvidiaError):
    """Model nie odpowiedział w budżecie czasu (timeout transportu)."""


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        seconds = float(value)
    except ValueError:
        return None
    return max(0.0, min(seconds, 30.0))


class NvidiaClient:
    """Minimalny klient OpenAI-compatible dla hosted NVIDIA NIM."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_s: float = 300.0,
        max_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
        provider_label: str = "NVIDIA",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self._provider = provider_label
        self._extra_headers = dict(extra_headers or {})
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key.strip()
        self._timeout = httpx.Timeout(timeout_s, connect=15.0, write=30.0, read=timeout_s)
        self._max_retries = max(0, min(max_retries, 5))
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self._timeout, transport=self._transport)

    def _headers(self, stream: bool = False) -> dict[str, str]:
        if not self._api_key:
            raise NvidiaError(
                f"Brak klucza dla dostawcy {self._provider} na serwerze", 503, False
            )
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if stream else "application/json",
            "User-Agent": "versus/0.5",
            **self._extra_headers,
        }
        return headers

    def _payload(
        self, model: str, messages: list[dict[str, Any]], stream: bool, params: dict[str, Any]
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"model": model, "messages": messages, "stream": stream}
        payload.update({k: v for k, v in params.items() if v is not None})
        if stream:
            # NIM zwraca końcowy chunk z usage; UI pokazuje licznik tokenów.
            payload["stream_options"] = {"include_usage": True}
        return payload

    async def _sleep_before_retry(self, attempt: int, response: httpx.Response | None) -> None:
        retry_after = _retry_after(response.headers.get("retry-after")) if response else None
        if retry_after is None:
            retry_after = min(8.0, 0.6 * (2**attempt)) + random.uniform(0, 0.35)
        log.warning("NIM retry in %.1fs (attempt %d)", retry_after, attempt + 1)
        await asyncio.sleep(retry_after)

    async def complete_message(
        self, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        payload = self._payload(model, messages, False, {})
        if tools:
            payload["tools"] = tools
        data = await self._post(payload)
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise NvidiaError("Nieprawidłowa odpowiedź modelu", 502, False) from exc
        return strip_reasoning_fields(message)

    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        content, _ = await self.complete_usage(model, messages, **params)
        return content

    async def complete_usage(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> tuple[str, dict[str, Any]]:
        """Jak `complete`, ale zwraca też `usage` z odpowiedzi (budżet tokenów)."""
        payload = self._payload(model, messages, False, params)
        data = await self._post(payload)
        try:
            message = data["choices"][0]["message"]
            if isinstance(message, dict):
                message = strip_reasoning_fields(message)
            content = message.get("content")
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise NvidiaError("Nieprawidłowa odpowiedź modelu", 502, False) from exc
        usage = data.get("usage")
        return content or "", usage if isinstance(usage, dict) else {}

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                async with self._client() as client:
                    response = await client.post(
                        f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=self._headers(),
                    )
                if response.status_code in RETRYABLE and attempt < self._max_retries:
                    await self._sleep_before_retry(attempt, response)
                    continue
                if response.status_code >= 400:
                    raise _error_from_response(response, provider=self._provider)
                try:
                    return response.json()
                except ValueError as exc:
                    raise NvidiaError("Model zwrócił niepoprawny JSON", 502, False) from exc
            except NvidiaError:
                raise
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                if attempt >= self._max_retries:
                    break
                await self._sleep_before_retry(attempt, None)
        log.warning("NIM request failed: %s", type(last_error).__name__ if last_error else "unknown")
        if isinstance(last_error, httpx.TimeoutException):
            raise NvidiaTimeout("Model nie odpowiedział w czasie", 504, True) from last_error
        raise NvidiaError("Model jest chwilowo niedostępny", 502, True) from last_error

    async def stream(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> AsyncIterator[bytes]:
        """Przekazuje SSE z NIM bez zmian. Ponawia tylko przed pierwszym bajtem."""
        payload = self._payload(model, messages, True, params)
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            started = False
            try:
                async with self._client() as client:
                    async with client.stream(
                        "POST",
                        f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=self._headers(stream=True),
                    ) as response:
                        if response.status_code >= 400:
                            body = (await response.aread()).decode("utf-8", "replace")
                            error = _error_from_response(response, body, provider=self._provider)
                            if response.status_code in RETRYABLE and attempt < self._max_retries:
                                await self._sleep_before_retry(attempt, response)
                                continue
                            raise error
                        async for chunk in response.aiter_bytes():
                            if chunk:
                                started = True
                            yield chunk
                        return
            except NvidiaError:
                raise
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                if started or attempt >= self._max_retries:
                    break
                await self._sleep_before_retry(attempt, None)
        log.warning("NIM stream failed: %s", type(last_error).__name__ if last_error else "unknown")
        raise NvidiaError("Strumień modelu został przerwany", 502, True) from last_error

    async def list_models(self) -> list[str]:
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                async with self._client() as client:
                    response = await client.get(
                        f"{self._base_url}/models", headers=self._headers()
                    )
                if response.status_code in RETRYABLE and attempt < self._max_retries:
                    await self._sleep_before_retry(attempt, response)
                    continue
                if response.status_code >= 400:
                    raise _error_from_response(response, provider=self._provider)
                return [str(m["id"]) for m in response.json().get("data", []) if m.get("id")]
            except NvidiaError:
                raise
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                if attempt >= self._max_retries:
                    break
                await self._sleep_before_retry(attempt, None)
        raise NvidiaError("Nie można pobrać katalogu modeli", 502, True) from last_error

    async def loaded_models(self) -> list[str]:
        return []


def _error_from_response(
    response: httpx.Response, body: str | None = None, provider: str = "NVIDIA"
) -> NvidiaError:
    status = response.status_code
    detail = ""
    raw = body
    if raw is None:
        try:
            raw = response.text
        except Exception:  # pragma: no cover - tylko diagnostyka
            raw = ""
    if raw:
        try:
            data = json.loads(raw)
            detail = str(data.get("detail") or data.get("message") or data.get("error") or "")
        except (ValueError, AttributeError):
            detail = raw
    detail = " ".join(detail.split())[:240]
    if status == 401:
        message = f"Klucz {provider} jest nieprawidłowy lub wygasł"
    elif status == 403:
        message = f"Ten klucz {provider} nie ma dostępu do wybranego modelu"
    elif status == 404:
        message = f"Wybrany model nie istnieje w katalogu {provider}"
    elif status == 429:
        message = f"Limit zapytań {provider} został osiągnięty. Spróbuj za chwilę."
    elif status >= 500:
        message = f"{provider} jest chwilowo niedostępny"
    else:
        message = f"{provider} odrzucił zapytanie"
    if detail and status not in (401, 403):
        message = f"{message}: {detail}"
    return NvidiaError(message, status, status in RETRYABLE)
