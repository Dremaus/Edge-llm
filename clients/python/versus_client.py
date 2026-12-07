"""Klient Versus dla aplikacji Dremaus (tylko biblioteka standardowa).

Zasady:
- token Versus zostaje na serwerze aplikacji; ten klient jest wywoływany z backendu,
- domyślnie `enabled=False` — aplikacja musi jawnie włączyć funkcję użytkownikiem,
- maskowanie PII przed wysyłką (ta sama semantyka co druga warstwa w Versus),
- błędy 401/403/429/502/503 i `{"error": ...}` w strumieniu są mapowane na wyjątki.

Przykład:

```python
client = VersusClient("https://dremauslab.pl/versus", token=os.environ["VERSUS_TOKEN"], app="signalsend")
if client.enabled:
    result = client.chat([{"role": "user", "content": mask_pii(prompt)}])
```
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Iterable, Iterator

USER_AGENT = "versus-python-client/0.1"


class VersusError(RuntimeError):
    """Błąd wywołania Versus; `status` to kod HTTP albo 0 dla błędu sieci."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class VersusDisabled(VersusError):
    """Funkcja wyłączona przez użytkownika albo brak konfiguracji."""


class VersusAuthError(VersusError):
    """401 — token nieprawidłowy lub unieważniony."""


class VersusForbidden(VersusError):
    """403 — token nie ma zakresu, profil wyłączony albo funkcja zablokowana."""


class VersusRateLimited(VersusError):
    """429 — limit zapytań albo dzienny budżet aplikacji."""


class VersusUnavailable(VersusError):
    """502/503/timeout — Versus lub model chwilowo niedostępny."""


# --- maskowanie PII (spójne z app/security/redact.py) --------------------
PII_LABELS = {
    "pesel": "[PESEL]",
    "nip": "[NIP]",
    "regon": "[REGON]",
    "iban": "[IBAN]",
    "phone": "[TELEFON]",
    "email": "[E-MAIL]",
}

_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}[ ]?[A-Z0-9]{1,4}\b")
_PESEL_RE = re.compile(r"(?<!\d)\d{11}(?!\d)")
_NIP_RE = re.compile(r"(?<!\d)\d{3}[- ]?\d{3}[- ]?\d{2}[- ]?\d{2}(?!\d)")
_REGON_RE = re.compile(r"(?<!\d)(?:\d{9}|\d{14})(?!\d)")
_EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?48[ -]?)?(?:\d{3}[ -]\d{3}[ -]\d{3}|\d{2}[ -]\d{3}[ -]\d{2}[ -]\d{2})(?!\d)"
    r"|(?<!\d)\+48\d{9}(?!\d)"
    r"|(?<!\d)0048\d{9}(?!\d)"
)


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def _valid_pesel(value: str) -> bool:
    digits = _digits(value)
    weights = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    total = sum(int(d) * w for d, w in zip(digits[:10], weights))
    month, day = int(digits[2:4]), int(digits[4:6])
    return (
        len(digits) == 11
        and (10 - total % 10) % 10 == int(digits[10])
        and 1 <= month % 20 <= 12
        and 1 <= day <= 31
    )


def _valid_nip(value: str) -> bool:
    digits = _digits(value)
    weights = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    total = sum(int(d) * w for d, w in zip(digits[:9], weights))
    return len(digits) == 10 and total % 11 != 10 and total % 11 == int(digits[9])


def _valid_regon(value: str) -> bool:
    digits = _digits(value)
    if len(digits) == 9:
        weights = (8, 9, 2, 3, 4, 5, 6, 7)
        return sum(int(d) * w for d, w in zip(digits[:8], weights)) % 11 % 10 == int(digits[8])
    if len(digits) == 14:
        weights9 = (8, 9, 2, 3, 4, 5, 6, 7)
        if sum(int(d) * w for d, w in zip(digits[:8], weights9)) % 11 % 10 != int(digits[8]):
            return False
        weights14 = (2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8)
        return (
            sum(int(d) * w for d, w in zip(digits[:13], weights14)) % 11 % 10 == int(digits[13])
        )
    return False


def _valid_iban(value: str) -> bool:
    compact = value.replace(" ", "").upper()
    if not 15 <= len(compact) <= 34 or not compact[:2].isalpha() or not compact[2:4].isdigit():
        return False
    tail = compact[4:] + compact[:4]
    digits = "".join(str(int(ch, 36)) if ch.isalpha() else ch for ch in tail)
    return int(digits) % 97 == 1


def mask_pii(text: str) -> str:
    """Maskuje dane osobowe przed wysłaniem do Versus."""
    if not text:
        return text

    def replace_iban(match: re.Match[str]) -> str:
        return PII_LABELS["iban"] if _valid_iban(match.group(0)) else match.group(0)

    text = _IBAN_RE.sub(replace_iban, text)
    text = _PESEL_RE.sub(
        lambda m: PII_LABELS["pesel"] if _valid_pesel(m.group(0)) else m.group(0), text
    )
    text = _NIP_RE.sub(lambda m: PII_LABELS["nip"] if _valid_nip(m.group(0)) else m.group(0), text)
    text = _REGON_RE.sub(
        lambda m: PII_LABELS["regon"] if _valid_regon(m.group(0)) else m.group(0), text
    )
    text = _PHONE_RE.sub(PII_LABELS["phone"], text)
    return _EMAIL_RE.sub(PII_LABELS["email"], text)


@dataclass
class ChatResult:
    text: str
    model: str
    raw: dict[str, Any]

    @property
    def structured(self) -> dict[str, Any] | None:
        value = self.raw.get("structured")
        return value if isinstance(value, dict) else None


class VersusClient:
    """Minimalny klient czatu i ekstrakcji tekstu."""

    def __init__(
        self,
        base_url: str,
        token: str = "",
        *,
        enabled: bool = True,
        app: str = "app",
        timeout_s: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._token = token.strip()
        self.enabled = bool(enabled and self._token)
        self.app = app
        self.timeout_s = timeout_s

    @classmethod
    def disabled(cls, app: str = "app", base_url: str = "") -> "VersusClient":
        """Klient w trybie wyłączonym: aplikacja ukrywa funkcję, nic nie wysyła."""
        return cls(base_url, "", enabled=False, app=app)

    def _require(self) -> None:
        if not self.enabled:
            raise VersusDisabled("Funkcja Versus jest wyłączona")

    def _open(self, path: str, payload: dict[str, Any] | None, *, stream: bool) -> Any:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(  # noqa: S310 - adres pochodzi z konfiguracji serwera
            f"{self.base_url}{path}",
            data=data,
            method="POST" if data is not None else "GET",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream" if stream else "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        return urllib.request.urlopen(request, timeout=self.timeout_s)  # noqa: S310

    def _raise_for(self, error: urllib.error.HTTPError, payload: dict[str, Any]) -> None:
        message = ""
        try:
            body = json.loads(error.read().decode("utf-8", "replace"))
            message = str(body.get("error") or body.get("detail") or "")
        except (ValueError, OSError):
            pass
        message = " ".join(message.split())[:200] or error.reason
        if error.code == 401:
            raise VersusAuthError(message, 401) from None
        if error.code == 403:
            raise VersusForbidden(message, 403) from None
        if error.code == 429:
            raise VersusRateLimited(message, 429) from None
        if error.code in (502, 503, 504):
            raise VersusUnavailable(message, error.code) from None
        raise VersusError(message, error.code) from None

    def chat(
        self,
        messages: Iterable[dict[str, Any]],
        *,
        model: str = "auto",
        save: bool = False,
        sources: list[dict[str, str]] | None = None,
        max_tokens: int | None = None,
    ) -> ChatResult:
        self._require()
        payload: dict[str, Any] = {
            "model": model,
            "save": save,
            "stream": False,
            "messages": list(messages),
        }
        if sources is not None:
            payload["sources"] = sources
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        try:
            with self._open("/v1/chat/completions", payload, stream=False) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            self._raise_for(error, payload)
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise VersusUnavailable(f"Versus niedostępny: {error}", 0) from error
        try:
            text = raw["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise VersusError("Nieprawidłowa odpowiedź Versus", 502) from error
        return ChatResult(text=text or "", model=str(raw.get("model", model)), raw=raw)

    def stream(
        self, messages: Iterable[dict[str, Any]], *, model: str = "auto", max_tokens: int | None = None
    ) -> Iterator[str]:
        """Strumień tekstu; błąd w strumieniu podnosi VersusError."""
        self._require()
        payload: dict[str, Any] = {
            "model": model,
            "save": False,
            "stream": True,
            "messages": list(messages),
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        try:
            response = self._open("/v1/chat/completions", payload, stream=True)
        except urllib.error.HTTPError as error:
            self._raise_for(error, payload)
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise VersusUnavailable(f"Versus niedostępny: {error}", 0) from error
        with response:
            for raw_line in response:
                line = raw_line.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    event = json.loads(data)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("error"):
                    raise VersusError(str(event["error"]), 502)
                try:
                    delta = event["choices"][0].get("delta", {}).get("content")
                except (KeyError, IndexError, TypeError, AttributeError):
                    continue
                if isinstance(delta, str):
                    yield delta

    def extract(self, name: str, data: bytes) -> dict[str, Any]:
        self._require()
        query = urllib.parse.urlencode({"name": name})
        request = urllib.request.Request(  # noqa: S310
            f"{self.base_url}/v1/extract?{query}",
            data=data,
            method="POST",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/octet-stream",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:  # noqa: S310
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            self._raise_for(error, {})
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise VersusUnavailable(f"Versus niedostępny: {error}", 0) from error
