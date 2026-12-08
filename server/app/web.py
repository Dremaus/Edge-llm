"""Bramka publicznego endpointu web ePapug.

Web jest anonimowy, więc musi ustąpić budce ZK/AS: nowe żądania web czekają,
gdy aktywne jest żądanie budki. Limit współbieżności i długości kolejki chroni
Acera przed zalaniem; po przekroczeniu czasu oczekiwania zwracamy 503.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator


class WebBusy(RuntimeError):
    """Brak miejsca w kolejce albo minął czas oczekiwania."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class WebGate:
    def __init__(self, max_concurrent: int = 2, max_queue: int = 8, timeout_s: float = 5.0) -> None:
        self._slots = asyncio.Semaphore(max(1, int(max_concurrent)))
        self._condition = asyncio.Condition()
        self._booth_active = 0
        self._waiters = 0
        self._max_queue = max(0, int(max_queue))
        self._timeout_s = max(0.0, float(timeout_s))

    @asynccontextmanager
    async def booth(self) -> AsyncIterator[None]:
        """Oznacza aktywne żądanie budki; nowe żądania web czekają."""
        async with self._condition:
            self._booth_active += 1
        try:
            yield
        finally:
            async with self._condition:
                self._booth_active -= 1
                if self._booth_active <= 0:
                    self._booth_active = 0
                    self._condition.notify_all()

    async def _wait_for_booth(self, deadline: float) -> None:
        async with self._condition:
            while self._booth_active > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise WebBusy("booth_priority")
                try:
                    await asyncio.wait_for(self._condition.wait(), remaining)
                except asyncio.TimeoutError:
                    raise WebBusy("booth_priority") from None

    @asynccontextmanager
    async def web(self) -> AsyncIterator[None]:
        """Zajmuje slot web po ustąpieniu budce. Pełna kolejka = natychmiastowe 503."""
        deadline = time.monotonic() + self._timeout_s
        async with self._condition:
            if self._waiters >= self._max_queue:
                raise WebBusy("queue_full")
            self._waiters += 1
        try:
            await self._wait_for_booth(deadline)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise WebBusy("queue_timeout")
            try:
                await asyncio.wait_for(self._slots.acquire(), remaining)
            except asyncio.TimeoutError:
                raise WebBusy("queue_timeout") from None
            try:
                yield
            finally:
                self._slots.release()
        finally:
            async with self._condition:
                self._waiters = max(0, self._waiters - 1)
