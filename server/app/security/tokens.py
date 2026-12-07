"""Tokeny dostępu per urządzenie (telefon).

- Token ma 256 bitów entropii i jest pokazywany tylko raz, przy tworzeniu.
- Na dysku trzymamy wyłącznie skrót SHA-256 (przy 256 bitach losowości wolny
  hash typu Argon2 nie jest potrzebny — nie da się go odgadnąć słownikowo).
- Porównanie w stałym czasie; plik zapisywany atomowo z uprawnieniami 0600.
- Każde urządzenie można osobno unieważnić.

Użycie (na urządzeniu):
    python -m app.security.tokens add "Telefon Witka"
    python -m app.security.tokens add-service signalsend "SignalSend prod" --scopes chat
    python -m app.security.tokens list
    python -m app.security.tokens revoke <id>

Token usługowy (`add-service`) ma zakresy `chat`, `extract`, `stt` i nie daje
dostępu do plików, pamięci, agenta, GitHuba, historii ani ustawień. Profil
aplikacji (app/profiles.py) wybiera prompt, modele i limity.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

TOKEN_PREFIX = "vs_"
DEFAULT_PATH = "/var/lib/versus/tokens.json"
SERVICE_SCOPES = frozenset({"chat", "extract", "stt"})
APP_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")


@dataclass
class DeviceToken:
    id: str
    name: str
    sha256: str
    created: int
    revoked: bool = False
    kind: str = "device"  # "device" (telefon/UI) albo "service" (aplikacja)
    scopes: list[str] = field(default_factory=list)
    app: str = ""  # klucz profilu aplikacji; tylko dla kind="service"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class TokenStore:
    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.Lock()
        self._tokens: dict[str, DeviceToken] = {}
        self._mtime: float | None = None
        self._load()

    # --- trwałość -------------------------------------------------------
    def _load(self) -> None:
        if not self._path or not self._path.exists():
            return
        mode = self._path.stat().st_mode & 0o777
        if os.name == "posix" and mode & 0o077:
            raise PermissionError(
                f"{self._path} ma zbyt szerokie uprawnienia ({oct(mode)}); wymagane 0600"
            )
        data = json.loads(self._path.read_text("utf-8"))
        self._tokens = {t["id"]: DeviceToken(**t) for t in data.get("tokens", [])}
        self._mtime = self._path.stat().st_mtime

    def _reload_if_changed(self) -> None:
        # Pozwala unieważnić token z CLI bez restartu serwera.
        if self._path and self._path.exists() and self._path.stat().st_mtime != self._mtime:
            self._load()

    def _save(self) -> None:
        if not self._path:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"tokens": [asdict(t) for t in self._tokens.values()]}, indent=2)
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=".tokens-")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self._path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        self._mtime = self._path.stat().st_mtime

    # --- API ------------------------------------------------------------
    def create(self, name: str) -> tuple[DeviceToken, str]:
        """Zwraca rekord i jawny token (do pokazania użytkownikowi tylko raz)."""
        name = name.strip()[:64] or "urządzenie"
        secret = TOKEN_PREFIX + secrets.token_urlsafe(32)
        record = DeviceToken(
            id=secrets.token_hex(4), name=name, sha256=_hash(secret), created=int(time.time())
        )
        with self._lock:
            self._reload_if_changed()
            self._tokens[record.id] = record
            self._save()
        return record, secret

    def create_service(
        self, app: str, name: str, scopes: list[str] | tuple[str, ...]
    ) -> tuple[DeviceToken, str]:
        """Token aplikacji: tylko wskazane zakresy, bez plików i historii."""
        if not APP_KEY_RE.fullmatch(app or ""):
            raise ValueError("Klucz aplikacji: małe litery, cyfry, '-' lub '_' (2–41 znaków)")
        clean_scopes = sorted({str(s).strip() for s in scopes if str(s).strip()})
        if not clean_scopes:
            raise ValueError("Token usługowy wymaga co najmniej jednego zakresu")
        unknown = set(clean_scopes) - SERVICE_SCOPES
        if unknown:
            raise ValueError(f"Nieznane zakresy: {', '.join(sorted(unknown))}")
        clean_name = name.strip()[:64] or f"aplikacja:{app}"
        secret = TOKEN_PREFIX + secrets.token_urlsafe(32)
        record = DeviceToken(
            id=secrets.token_hex(4),
            name=clean_name,
            sha256=_hash(secret),
            created=int(time.time()),
            kind="service",
            scopes=clean_scopes,
            app=app,
        )
        with self._lock:
            self._reload_if_changed()
            self._tokens[record.id] = record
            self._save()
        return record, secret

    def revoke(self, token_id: str) -> bool:
        with self._lock:
            self._reload_if_changed()
            record = self._tokens.get(token_id)
            if not record:
                return False
            record.revoked = True
            self._save()
            return True

    def list(self) -> list[DeviceToken]:
        with self._lock:
            self._reload_if_changed()
            return list(self._tokens.values())

    def verify(self, presented: str) -> DeviceToken | None:
        """Zwraca urządzenie dla poprawnego tokenu albo None."""
        if not presented or not presented.startswith(TOKEN_PREFIX) or len(presented) > 128:
            return None
        digest = _hash(presented)
        with self._lock:
            self._reload_if_changed()
            match: DeviceToken | None = None
            # Przechodzimy po wszystkich rekordach, żeby czas nie zależał od pozycji.
            for record in self._tokens.values():
                if hmac.compare_digest(record.sha256, digest) and not record.revoked:
                    match = record
            return match


def _cli(argv: list[str]) -> int:
    path = os.environ.get("EDGE_TOKENS_FILE", DEFAULT_PATH)
    store = TokenStore(path)
    if argv[:1] == ["add"] and len(argv) >= 2:
        record, secret = store.create(" ".join(argv[1:]))
        print(f"id: {record.id}\nnazwa: {record.name}\ntoken (pokazywany tylko raz): {secret}")  # codeql[py/clear-text-logging-sensitive-data]
        return 0
    if argv[:1] == ["add-service"]:
        rest = argv[1:]
        scopes: list[str] = ["chat"]
        if "--scopes" in rest:
            index = rest.index("--scopes")
            if index + 1 >= len(rest):
                print("--scopes wymaga listy, np. chat,extract")
                return 2
            scopes = rest[index + 1].split(",")
            rest = rest[:index] + rest[index + 2 :]
        if len(rest) != 2:
            print(__doc__)
            return 2
        app, name = rest
        try:
            record, secret = store.create_service(app, name, scopes)
        except ValueError as exc:
            print(f"Błąd: {exc}")
            return 2
        # Token jest pokazywany raz, to cel CLI; nie trafia do logów serwera.
        print(f"id: {record.id}\naplikacja: {record.app}\nzakresy: {', '.join(record.scopes)}\nnazwa: {record.name}\ntoken (pokazywany tylko raz): {secret}")  # codeql[py/clear-text-logging-sensitive-data]
        return 0
    if argv[:1] == ["list"]:
        for t in store.list():
            state = "UNIEWAŻNIONY" if t.revoked else "aktywny"
            extra = f"  [{t.kind}:{t.app}:{','.join(t.scopes)}]" if t.kind == "service" else ""
            print(
                f"{t.id}  {state:12}  {time.strftime('%Y-%m-%d', time.localtime(t.created))}  "
                f"{t.name}{extra}"
            )
        return 0
    if len(argv) == 2 and argv[0] == "revoke":
        ok = store.revoke(argv[1])
        print("unieważniono" if ok else "nie znaleziono")
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
