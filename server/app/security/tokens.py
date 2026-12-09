"""Tokeny dostępu per urządzenie (telefon).

- Token ma 256 bitów entropii i jest pokazywany tylko raz, przy tworzeniu.
- Na dysku trzymamy wyłącznie skrót SHA-256 (przy 256 bitach losowości wolny
  hash typu Argon2 nie jest potrzebny, nie da się go odgadnąć słownikowo).
- Porównanie w stałym czasie; plik zapisywany atomowo z uprawnieniami 0600.
- Każdy token zapisuje źródło utworzenia (`pairing`, `cli-device`,
  `cli-service`). Stare wpisy bez pola `source` pokazują `?`.
- Każde urządzenie można osobno unieważnić.

Użycie (na urządzeniu):
    python -m app.security.tokens add "Telefon Witka" [--out plik]
    python -m app.security.tokens add-service signalsend "SignalSend prod" --scopes chat [--out plik]
    python -m app.security.tokens list
    python -m app.security.tokens grant <id> repos
    python -m app.security.tokens revoke-scope <id> repos
    python -m app.security.tokens revoke <id>

Token nie jest wypisywany na standardowe wyjście. CLI zapisuje go do nowego
pliku z uprawnieniami 0600 (domyślnie `token-<id>.txt` obok pliku tokenów)
i pokazuje tylko ścieżkę. Po przekazaniu tokenu operator usuwa plik.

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

from .redact import mask_secrets

TOKEN_PREFIX = "vs_"
DEFAULT_PATH = "/var/lib/versus/tokens.json"
SERVICE_SCOPES = frozenset({"chat", "extract", "stt", "booth", "web"})
DEVICE_SCOPES = frozenset({"repos"})
SOURCES = frozenset({"pairing", "cli-device", "cli-service"})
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
    source: str = ""  # pairing | cli-device | cli-service; stare wpisy: ""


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
        # Wsteczna zgodność: stare wpisy nie mają pól scopes/kind/app/source.
        self._tokens = {
            t["id"]: DeviceToken(
                id=t["id"],
                name=t.get("name", ""),
                sha256=t.get("sha256", ""),
                created=int(t.get("created", 0)),
                revoked=bool(t.get("revoked", False)),
                kind=t.get("kind", "device"),
                scopes=list(t.get("scopes") or []),
                app=t.get("app", ""),
                source=t.get("source", ""),
            )
            for t in data.get("tokens", [])
        }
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
    def create(
        self,
        name: str,
        scopes: list[str] | tuple[str, ...] = (),
        source: str = "",
    ) -> tuple[DeviceToken, str]:
        """Zwraca rekord i jawny token (do pokazania użytkownikowi tylko raz)."""
        name = name.strip()[:64] or "urządzenie"
        clean_scopes = sorted({str(s).strip() for s in scopes if str(s).strip()})
        unknown = set(clean_scopes) - DEVICE_SCOPES
        if unknown:
            raise ValueError(f"Nieznane zakresy urządzenia: {', '.join(sorted(unknown))}")
        if source and source not in SOURCES:
            raise ValueError(f"Nieznane źródło tokenu: {source}")
        secret = TOKEN_PREFIX + secrets.token_urlsafe(32)
        record = DeviceToken(
            id=secrets.token_hex(4),
            name=name,
            sha256=_hash(secret),
            created=int(time.time()),
            scopes=clean_scopes,
            source=source,
        )
        with self._lock:
            self._reload_if_changed()
            self._tokens[record.id] = record
            self._save()
        return record, secret

    def create_service(
        self,
        app: str,
        name: str,
        scopes: list[str] | tuple[str, ...],
        source: str = "",
    ) -> tuple[DeviceToken, str]:
        """Token aplikacji: tylko wskazane zakresy, bez plików i historii."""
        if not APP_KEY_RE.fullmatch(app or ""):
            raise ValueError("Klucz aplikacji: małe litery, cyfry, '-' lub '_' (2–41 znaków)")
        if source and source not in SOURCES:
            raise ValueError(f"Nieznane źródło tokenu: {source}")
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
            source=source,
        )
        with self._lock:
            self._reload_if_changed()
            self._tokens[record.id] = record
            self._save()
        return record, secret

    def grant(self, token_id: str, scope: str) -> bool:
        """Nadaje zakres urządzeniu (tylko kind=device)."""
        if scope not in DEVICE_SCOPES:
            raise ValueError(f"Nieznany zakres urządzenia: {scope}")
        with self._lock:
            self._reload_if_changed()
            record = self._tokens.get(token_id)
            if not record or record.kind != "device":
                return False
            if scope not in record.scopes:
                record.scopes = sorted({*record.scopes, scope})
                self._save()
            return True

    def revoke_scope(self, token_id: str, scope: str) -> bool:
        """Odbiera zakres; zmiana działa od razu (mtime przeładowania)."""
        with self._lock:
            self._reload_if_changed()
            record = self._tokens.get(token_id)
            if not record:
                return False
            if scope in record.scopes:
                record.scopes = [item for item in record.scopes if item != scope]
                self._save()
            return True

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

    def get(self, token_id: str) -> DeviceToken | None:
        with self._lock:
            self._reload_if_changed()
            return self._tokens.get(token_id)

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


def format_created(created: int) -> str:
    """Czas utworzenia w strefie lokalnej: YYYY-MM-DD HH:MM UTC±HH:MM."""
    local = time.localtime(created)
    stamp = time.strftime("%Y-%m-%d %H:%M", local)
    offset = time.strftime("%z", local)
    if len(offset) != 5:
        offset = "+0000"
    return f"{stamp} UTC{offset[:3]}:{offset[3:]}"


def audit_line(
    action: str,
    entry_id: str,
    name: str,
    scopes: list[str] | tuple[str, ...],
    source: str,
) -> str:
    """Bezpieczna linia audytu: id, nazwa, zakresy, źródło. Bez kodu/hasha/sekretu."""
    clean_name = mask_secrets(json.dumps(name, ensure_ascii=False))
    clean_scopes = ",".join(scopes) or "-"
    clean_source = source if source in SOURCES else "?"
    return (
        f"token-audit event={action} id={entry_id} "
        f"device={clean_name} scopes={clean_scopes} source={clean_source}"
    )


def _take_out(argv: list[str]) -> tuple[list[str], str | None]:
    """Wydziela `--out <ścieżka>` z argumentów CLI."""
    if "--out" not in argv:
        return argv, None
    index = argv.index("--out")
    if index + 1 >= len(argv) or argv[index + 1].startswith("--"):
        raise ValueError("--out wymaga ścieżki pliku")
    return argv[:index] + argv[index + 2 :], argv[index + 1]


def _token_file(default_path: str, token_id: str, out: str | None) -> Path:
    if out:
        return Path(out)
    return Path(default_path).parent / f"token-{token_id}.txt"


def _save_token_file(path: Path, secret: str) -> None:
    """Zapisuje token do nowego pliku 0600; istniejącego pliku nie nadpisuje."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(secret + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _report_token(
    store: TokenStore,
    record: DeviceToken,
    secret: str,
    out: str | None,
    default_path: str,
    fields: list[str],
) -> int:
    target = _token_file(default_path, record.id, out)
    try:
        _save_token_file(target, secret)
    except OSError as exc:
        store.revoke(record.id)
        print(f"Błąd: nie zapisano tokenu w {target}: {exc}")
        print("Token unieważniony; spróbuj ponownie z inną ścieżką.")
        return 1
    print("\n".join([f"id: {record.id}", *fields, f"token: {target} (0600)"]))
    print("Przekaż token operatorowi, a potem usuń plik.")
    return 0


def _cli(argv: list[str]) -> int:
    path = os.environ.get("EDGE_TOKENS_FILE", DEFAULT_PATH)
    store = TokenStore(path)
    if argv[:1] == ["add"]:
        try:
            rest, out = _take_out(argv[1:])
        except ValueError as exc:
            print(f"Błąd: {exc}")
            return 2
        name = " ".join(rest).strip()
        if not name:
            print(__doc__)
            return 2
        record, secret = store.create(name, source="cli-device")
        return _report_token(
            store,
            record,
            secret,
            out,
            path,
            [f"nazwa: {record.name}", f"źródło: {record.source}"],
        )
    if argv[:1] == ["add-service"]:
        rest = argv[1:]
        try:
            rest, out = _take_out(rest)
        except ValueError as exc:
            print(f"Błąd: {exc}")
            return 2
        scopes: list[str] = ["chat"]
        if "--scopes" in rest:
            index = rest.index("--scopes")
            if index + 1 >= len(rest) or rest[index + 1].startswith("--"):
                print("--scopes wymaga listy, np. chat,extract")
                return 2
            scopes = rest[index + 1].split(",")
            rest = rest[:index] + rest[index + 2 :]
        if len(rest) != 2:
            print(__doc__)
            return 2
        app, name = rest
        try:
            record, secret = store.create_service(
                app, name, scopes, source="cli-service"
            )
        except ValueError as exc:
            print(f"Błąd: {exc}")
            return 2
        return _report_token(
            store,
            record,
            secret,
            out,
            path,
            [
                f"aplikacja: {record.app}",
                f"zakresy: {', '.join(record.scopes)}",
                f"nazwa: {record.name}",
                f"źródło: {record.source}",
            ],
        )
    if argv[:1] == ["list"]:
        for t in store.list():
            state = "uniewazniony" if t.revoked else "aktywny"
            app = f"  app={t.app}" if t.kind == "service" and t.app else ""
            scopes = ",".join(t.scopes) if t.scopes else "-"
            source = t.source or "?"
            print(
                f"{t.id}  {state:11}  {t.kind:7}  source={source:11}  "
                f"scopes={scopes:12}  {format_created(t.created)}  {t.name}{app}"
            )
        return 0
    if len(argv) == 3 and argv[0] == "grant":
        token_id, scope = argv[1], argv[2]
        try:
            ok = store.grant(token_id, scope)
        except ValueError as exc:
            print(f"Błąd: {exc}")
            return 2
        print("nadano" if ok else "nie znaleziono urządzenia")
        return 0 if ok else 1
    if len(argv) == 3 and argv[0] == "revoke-scope":
        ok = store.revoke_scope(argv[1], argv[2])
        print("odebrano" if ok else "nie znaleziono urządzenia")
        return 0 if ok else 1
    if len(argv) == 2 and argv[0] == "revoke":
        ok = store.revoke(argv[1])
        print("unieważniono" if ok else "nie znaleziono")
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
