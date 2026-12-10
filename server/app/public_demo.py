"""Publiczne demo Versus: jeden model, bez tokenów, bez zapisu.

Demo jest celowo oddzielone od API urządzeń:
- brak tokenu i parowania,
- tylko jeden model z allowlisty,
- brak plików, repozytoriów, pamięci i narzędzi,
- limity per IP i globalny dzienny trzymane wyłącznie w pamięci,
- żadnych zapisów rozmów, plików ani treści w logach.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from typing import Any

from .security.ratelimit import TokenBucket

# Allowlista jest celowo krótka. `VERSUS_PUBLIC_DEMO_MODEL` wybiera dokładnie
# jeden model; wartość spoza mapy wyłącza demo (503), zamiast iść domyślnym
# klientem. Dostawca jest przypinany w routerze, więc demo nie spada na inny
# model przy braku klucza.
PUBLIC_DEMO_MODELS: dict[str, str] = {
    "qwen/qwen3.8-27b": "groq",
    "nvidia/nemotron-3.5-bolt-e4b": "nvidia",
    "nvidia/nemotron-3-ultra-550b-a55b": "nvidia",
    "qwen3.5:4b": "ollama",
}

PUBLIC_DEMO_SYSTEM = (
    "Jesteś Versus w publicznym demo. Odpowiadasz po polsku, krótko i rzeczowo. "
    "Nie masz dostępu do plików, repozytoriów, pamięci ani narzędzi. "
    "Nie prosisz o dane osobowe i nie twierdzisz, że cokolwiek zapisujesz. "
    "Gdy pytanie wymaga danych użytkownika, poproś o wersję bez danych osobowych."
)
PUBLIC_DEMO_ERROR = "Asystent chwilowo niedostępny"

_ALLOWED_ROLES = frozenset({"user", "assistant"})
_ALLOWED_FIELDS = frozenset({"messages", "message"})


class DemoValidationError(ValueError):
    """Błąd treści demo; komunikat jest bezpieczny do pokazania klientowi."""


class PublicDemoLimiter:
    """Limit per IP (token bucket) + globalny dzienny licznik w pamięci."""

    def __init__(
        self,
        rate_per_min: float,
        burst: int,
        daily_calls: int,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._rate = max(0.1, float(rate_per_min))
        self._bucket = TokenBucket(rate_per_min, max(1, int(burst)), clock=clock)
        self._daily_limit = max(0, int(daily_calls))
        self._clock = clock
        self._lock = threading.Lock()
        self._day = -1
        self._count = 0

    def check(self, key: str) -> tuple[bool, int]:
        """Zwraca (dozwolone, Retry-After w sekundach)."""
        if not self._bucket.allow(key):
            return False, max(1, int(math.ceil(60.0 / self._rate)))
        now = self._clock()
        day = int(now // 86400)
        with self._lock:
            if day != self._day:
                self._day = day
                self._count = 0
            if self._count >= self._daily_limit:
                return False, max(1, int(math.ceil(86400 - (now % 86400))))
            self._count += 1
        return True, 0


def parse_demo_body(body: Any, max_messages: int, max_chars: int) -> list[dict[str, str]]:
    """Tylko role user/assistant, bez pól tools/files/model; limit znaków."""
    if not isinstance(body, dict):
        raise DemoValidationError("Nieprawidłowe zapytanie")
    unknown = set(body) - _ALLOWED_FIELDS
    if unknown:
        raise DemoValidationError("Demo przyjmuje tylko wiadomości")
    if "message" in body and "messages" in body:
        raise DemoValidationError("Użyj pola message albo messages")
    if "message" in body:
        raw = [{"role": "user", "content": body["message"]}]
    else:
        raw = body.get("messages")
    if not isinstance(raw, list) or not raw:
        raise DemoValidationError("Brak wiadomości")
    if len(raw) > max(1, int(max_messages)):
        raise DemoValidationError("Zbyt wiele wiadomości")
    cleaned: list[dict[str, str]] = []
    total = 0
    for item in raw:
        if not isinstance(item, dict) or set(item) - {"role", "content"}:
            raise DemoValidationError("Nieprawidłowa wiadomość")
        role = item.get("role")
        content = item.get("content")
        if role not in _ALLOWED_ROLES:
            raise DemoValidationError("Nieprawidłowa rola wiadomości")
        if not isinstance(content, str) or not content.strip():
            raise DemoValidationError("Pusta wiadomość")
        if len(content) > max_chars:
            raise DemoValidationError("Wiadomość jest za długa")
        total += len(content)
        if total > max_chars:
            raise DemoValidationError("Rozmowa jest za długa")
        cleaned.append({"role": role, "content": content})
    if cleaned[-1]["role"] != "user":
        raise DemoValidationError("Ostatnia wiadomość musi być od użytkownika")
    return cleaned
