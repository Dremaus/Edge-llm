"""Parowanie telefonu jednorazowym kodem (wyświetlanym jako kod QR).

Przebieg:
1. Na urządzeniu (konsola/SSH) uruchamiamy `python -m app.security.pairing new`.
   Powstaje kod ważny 10 minut (TTL zmienia `EDGE_PAIRING_TTL_S`, 60 s – 7 dni),
   wyświetlany jako QR z adresem urządzenia. `new N` tworzy N kodów (1-50).
2. Aplikacja skanuje QR i wysyła kod na `POST /v1/pair`.
3. Serwer wymienia kod na token urządzenia (pokazywany tylko raz) i spala kod.
   `new --repos` tworzy kod, którego urządzenie od razu dostaje zakres
   `repos` (dostęp do repozytoriów GitHub tylko dla właściciela).

Zabezpieczenia:
- kod ma 50 bitów losowości, żyje 10 minut i działa tylko raz,
- na dysku tylko skrót SHA-256 kodu (plik 0600),
- po 10 błędnych próbach wszystkie aktywne kody są unieważniane
  (dodatkowo działa blokada adresu IP po 5 nieudanych próbach w API),
- kod da się wygenerować tylko lokalnie na urządzeniu — nie ma do tego endpointu.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .tokens import TokenStore

CODE_TTL_S = 600
MIN_TTL_S = 60
MAX_TTL_S = 7 * 24 * 3600
MAX_BATCH = 50
MAX_BAD_ATTEMPTS = 10
DEFAULT_PATH = "/var/lib/versus/pairing.json"


def _env_ttl_s() -> int:
    """TTL kodu z `EDGE_PAIRING_TTL_S` (60 s – 7 dni); domyślnie 10 minut."""
    raw = os.environ.get("EDGE_PAIRING_TTL_S", "").strip()
    try:
        value = int(raw)
    except ValueError:
        return CODE_TTL_S
    return max(MIN_TTL_S, min(MAX_TTL_S, value))


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _normalize(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


class PairingError(Exception):
    pass


class PairingManager:
    def __init__(
        self,
        tokens: TokenStore,
        path: str | os.PathLike[str] | None = None,
        clock: Callable[[], float] = time.time,
        ttl_s: int | None = None,
    ) -> None:
        self._tokens = tokens
        self._path = Path(path) if path else None
        self._clock = clock
        self._ttl_s = max(MIN_TTL_S, min(MAX_TTL_S, ttl_s)) if ttl_s else _env_ttl_s()
        self._lock = threading.Lock()
        self._mem: dict = {"codes": [], "bad_attempts": 0}

    # --- trwałość (kod tworzy CLI, wymienia serwer — osobne procesy) -----
    def _read(self) -> dict:
        if not self._path:
            return self._mem
        if not self._path.exists():
            return {"codes": [], "bad_attempts": 0}
        if self._path.stat().st_mode & 0o077 and os.name == "posix":
            raise PermissionError(f"{self._path} musi mieć uprawnienia 0600")
        return json.loads(self._path.read_text("utf-8"))

    def _write(self, data: dict) -> None:
        if not self._path:
            self._mem = data
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=".pairing-")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(tmp, self._path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def _prune(self, data: dict) -> dict:
        now = self._clock()
        data["codes"] = [c for c in data["codes"] if c["expires"] > now]
        return data

    # --- API ------------------------------------------------------------
    def new_code(
        self, scopes: list[str] | tuple[str, ...] = ()
    ) -> tuple[str, float]:
        """Zwraca kod (np. 'K7Q2-M9XA-3F') i czas wygaśnięcia."""
        raw = base64.b32encode(secrets.token_bytes(7)).decode()[:10]  # 50 bitów
        expires = self._clock() + self._ttl_s
        with self._lock:
            data = self._prune(self._read())
            data["codes"].append(
                {
                    "sha256": _hash(raw),
                    "expires": expires,
                    "scopes": [str(scope) for scope in scopes],
                }
            )
            data["bad_attempts"] = 0
            self._write(data)
        return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}", expires

    def redeem(self, code: str, device_name: str) -> tuple[str, str, list[str]]:
        """Wymienia kod na (device_id, token, scopes). Rzuca PairingError przy błędzie."""
        normalized = _normalize(code or "")
        if len(normalized) != 10:
            raise PairingError("Nieprawidłowy kod")
        digest = _hash(normalized)
        with self._lock:
            data = self._prune(self._read())
            match = None
            for entry in data["codes"]:
                if hmac.compare_digest(entry["sha256"], digest):
                    match = entry
            if match is None:
                data["bad_attempts"] = data.get("bad_attempts", 0) + 1
                if data["bad_attempts"] >= MAX_BAD_ATTEMPTS:
                    data["codes"] = []  # zbyt wiele prób — spalamy wszystkie kody
                    data["bad_attempts"] = 0
                self._write(data)
                raise PairingError("Nieprawidłowy lub wygasły kod")
            data["codes"].remove(match)  # kod jednorazowy
            self._write(data)
        record, token = self._tokens.create(
            device_name or "Telefon",
            scopes=match.get("scopes") or [],
            source="pairing",
        )
        return record.id, token, list(record.scopes)


def _print_qr(payload: str) -> None:
    if shutil.which("qrencode"):
        subprocess.run(["qrencode", "-t", "ANSIUTF8", payload], check=False)  # noqa: S603,S607
    else:
        print("(zainstaluj 'qrencode', aby zobaczyć kod QR)")


def _cli(argv: list[str]) -> int:
    if not argv or argv[0] != "new":
        print(__doc__)
        return 2
    rest = argv[1:]
    scopes: list[str] = []
    if "--repos" in rest:
        rest = [item for item in rest if item != "--repos"]
        scopes = ["repos"]
    try:
        count = int(rest[0]) if rest else 1
    except ValueError:
        print(f"Liczba kodów musi być liczbą 1-{MAX_BATCH}")
        return 2
    if not 1 <= count <= MAX_BATCH:
        print(f"Liczba kodów musi być w zakresie 1-{MAX_BATCH}")
        return 2

    tokens = TokenStore(os.environ.get("EDGE_TOKENS_FILE", "/var/lib/versus/tokens.json"))
    manager = PairingManager(tokens, os.environ.get("EDGE_PAIRING_FILE", DEFAULT_PATH))
    url = os.environ.get("EDGE_PUBLIC_URL", "")
    codes = [manager.new_code(scopes=scopes) for _ in range(count)]

    if count == 1:
        code, _ = codes[0]
        payload = json.dumps({"v": 1, "url": url, "code": code}, separators=(",", ":"))
        _print_qr(payload)
    else:
        ttl_min = max(1, round((codes[0][1] - time.time()) / 60))
        print(f"Kody parowania: {count} (jednorazowe, ważne {ttl_min} min)")

    for index, (code, expires) in enumerate(codes, start=1):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(expires))
        prefix = f"{index:2d}. " if count > 1 else ""
        print(f"{prefix}{code}  (ważny do {stamp})")
    if not url:
        print("Wskazówka: ustaw EDGE_PUBLIC_URL, żeby QR zawierał adres.")
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
