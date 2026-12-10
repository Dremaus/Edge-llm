"""Publiczne demo Versus: jeden model, bez tokenów, bez zapisu.

Demo jest celowo oddzielone od API urządzeń:
- brak tokenu i parowania,
- tylko jeden model z allowlisty,
- brak plików, repozytoriów, pamięci i narzędzi,
- limity per IP i globalny dzienny trzymane wyłącznie w pamięci,
- żadnych zapisów rozmów, plików ani treści w logach.
"""

from __future__ import annotations

import ipaddress
import math
import threading
import time
from collections.abc import Callable, Iterable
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
    """Limit per IP, globalny RPM, globalny TPM i globalny dzienny licznik."""

    def __init__(
        self,
        rate_per_min: float,
        burst: int,
        daily_calls: int,
        global_rpm: float = 5.0,
        tokens_per_min: int = 1500,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._rate = max(0.1, float(rate_per_min))
        self._bucket = TokenBucket(rate_per_min, max(1, int(burst)), clock=clock)
        # P4: demo nie może zjeść zapasu Groq dla profili produktów.
        self._global_rpm = min(5.0, max(0.1, float(global_rpm)))
        self._global_bucket = TokenBucket(
            self._global_rpm, max(1, int(self._global_rpm)), clock=clock
        )
        self._tpm = min(1500, max(0, int(tokens_per_min)))
        self._daily_limit = min(200, max(0, int(daily_calls)))
        self._clock = clock
        self._lock = threading.Lock()
        self._day = -1
        self._count = 0
        self._tokens: dict[int, tuple[float, int]] = {}
        self._next_id = 1

    def check(self, key: str) -> tuple[bool, int]:
        """Per IP + globalny RPM + globalny dzienny. Zwraca Retry-After."""
        if not self._bucket.allow(key):
            return False, max(1, int(math.ceil(60.0 / self._rate)))
        if not self._global_bucket.allow("global"):
            return False, max(1, int(math.ceil(60.0 / self._global_rpm)))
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

    def reserve_tokens(self, tokens: int) -> tuple[bool, int, int | None]:
        """Rezerwuje budżet TPM przed wywołaniem modelu."""
        reserve = max(1, int(tokens))
        now = self._clock()
        with self._lock:
            self._prune(now)
            if self._tpm <= 0:
                return False, 60, None
            used = sum(value for _, value in self._tokens.values())
            if used + reserve > self._tpm:
                oldest = min((ts for ts, _ in self._tokens.values()), default=now)
                retry = max(1, int(math.ceil(60.0 - (now - oldest))))
                return False, retry, None
            reservation = self._next_id
            self._next_id += 1
            self._tokens[reservation] = (now, reserve)
            return True, 0, reservation

    def settle(self, reservation: int | None, tokens: int) -> None:
        """Po odpowiedzi zamienia rezerwację na rzeczywiste zużycie tokenów."""
        if reservation is None:
            return
        with self._lock:
            event = self._tokens.get(reservation)
            if event is not None:
                self._tokens[reservation] = (event[0], max(0, int(tokens)))

    def _prune(self, now: float) -> None:
        for reservation, (ts, _) in list(self._tokens.items()):
            if now - ts >= 60:
                del self._tokens[reservation]


def resolve_client_ip(peer: str, forwarded: str, trusted: Iterable[str]) -> str:
    """Bierze pierwszy X-Forwarded-For tylko od zaufanego proxy."""
    peer = (peer or "unknown").strip()
    if forwarded and _is_trusted(peer, trusted):
        candidate = forwarded.split(",", 1)[0].strip()
        if candidate:
            try:
                ipaddress.ip_address(candidate)
            except ValueError:
                return peer[:64]
            return candidate[:64]
    return peer[:64]


def _is_trusted(peer: str, trusted: Iterable[str]) -> bool:
    for item in trusted:
        item = item.strip()
        if not item:
            continue
        if "/" in item:
            try:
                if ipaddress.ip_address(peer) in ipaddress.ip_network(item, strict=False):
                    return True
            except ValueError:
                continue
        else:
            try:
                if ipaddress.ip_address(peer) == ipaddress.ip_address(item):
                    return True
            except ValueError:
                # TestClient używa nazwy "testclient"; dopuszczamy dokładne dopasowanie.
                if peer == item:
                    return True
    return False


def estimate_tokens(messages: Iterable[dict[str, Any]]) -> int:
    """Konserwatywny szacunek tokenów: 3 znaki na token, minimum 1."""
    total = 0
    for message in messages:
        content = message.get("content") if isinstance(message, dict) else ""
        if isinstance(content, str):
            total += max(1, int(math.ceil(len(content) / 3)))
    return max(1, total)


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
