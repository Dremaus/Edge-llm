"""Minimalny, read-only klient GitHub API dla Versus.

Zasady:
- wyłącznie odczyt (repos, tree, file); brak commitów, issue i ustawień,
- token nigdy nie trafia do logów ani odpowiedzi,
- owner/repo/path/ref są walidowane przed złożeniem URL-a,
- odpowiedzi są ograniczane rozmiarem, żeby model/UI nie dostał 50 MB śmieci.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import re
from typing import Any
from urllib.parse import quote

import httpx

MAX_FILE_CHARS = 100_000
MAX_JSON_BYTES = 2_000_000
RETRYABLE = {429, 500, 502, 503, 504}
OWNER_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
REF_RE = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz",
    ".tar", ".jar", ".apk", ".exe", ".dll", ".so", ".dylib", ".wasm", ".woff",
    ".woff2", ".ttf", ".mp3", ".mp4", ".mov", ".bin",
}
API_PATH_RE = re.compile(
    r"^/(?:user/repos|users/[A-Za-z0-9_.-]{1,100}/repos|"
    r"repos/[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}/contents"
    r"(?:/[A-Za-z0-9%._~!$&'()*+,;=:@/-]{1,400})?)$"
)


def validate_api_path(path: str) -> str:
    """Allowlist ścieżek GitHub API; Nigdy nie składamy URL-a z dowolnego stringa."""
    if not API_PATH_RE.fullmatch(path or ""):
        raise GitHubError("Niedozwolona ścieżka GitHub API", 400)
    return path


class GitHubError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def validate_owner(value: str, what: str = "owner") -> str:
    if not OWNER_RE.fullmatch(value or ""):
        raise GitHubError(f"Nieprawidłowy {what}", 400)
    return value


def validate_path(value: str) -> str:
    path = (value or "").strip().strip("/")
    if not path:
        return ""
    if len(path) > 300 or "\x00" in path or "\\" in path:
        raise GitHubError("Nieprawidłowa ścieżka", 400)
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise GitHubError("Nieprawidłowa ścieżka", 400)
    if any(len(part) > 100 for part in parts):
        raise GitHubError("Nieprawidłowa ścieżka", 400)
    return "/".join(parts)


def validate_ref(value: str) -> str:
    ref = (value or "").strip()
    if not ref:
        return ""
    if not REF_RE.fullmatch(ref) or ".." in ref or ref.startswith("/"):
        raise GitHubError("Nieprawidłowy ref", 400)
    return ref


class GitHubClient:
    def __init__(
        self,
        token: str = "",
        user: str = "Dremaus",
        base_url: str = "https://api.github.com",
        timeout_s: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = token.strip()
        self._user = validate_owner(user or "Dremaus", "użytkownik GitHub")
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_s, connect=8.0)
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Versus/0.5",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        path = validate_api_path(path)
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                    response = await client.get(
                        httpx.URL(f"{self._base_url}{path}"), params=params, headers=self._headers()
                    )
                if response.status_code in RETRYABLE and attempt == 0:
                    await asyncio.sleep(0.6)
                    continue
                if response.status_code >= 400:
                    raise _error_from_response(response)
                if len(response.content) > MAX_JSON_BYTES:
                    raise GitHubError("Odpowiedź GitHub jest zbyt duża", 502)
                return response.json()
            except GitHubError:
                raise
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                if attempt == 0:
                    await asyncio.sleep(0.6)
                    continue
        raise GitHubError("GitHub jest chwilowo niedostępny", 502) from last_error

    async def repos(self, limit: int = 30) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 100))
        if self._token:
            path = "/user/repos"
            params = {
                "sort": "updated",
                "per_page": limit,
                "affiliation": "owner,collaborator,organization_member",
            }
        else:
            path = f"/users/{quote(self._user, safe='')}/repos"
            params = {"sort": "updated", "per_page": limit}
        data = await self._get(path, params)
        return [
            {
                "id": item.get("id"),
                "name": item.get("name"),
                "full_name": item.get("full_name"),
                "private": bool(item.get("private")),
                "description": item.get("description"),
                "language": item.get("language"),
                "default_branch": item.get("default_branch"),
                "updated_at": item.get("updated_at"),
                "html_url": item.get("html_url"),
            }
            for item in data
            if isinstance(item, dict) and item.get("full_name")
        ]

    async def tree(self, owner: str, repo: str, path: str = "", ref: str = "") -> list[dict[str, Any]]:
        owner = validate_owner(owner)
        repo = validate_owner(repo, "repozytorium")
        path = validate_path(path)
        ref = validate_ref(ref)
        encoded = "/".join(quote(part, safe="") for part in path.split("/")) if path else ""
        params = {"ref": ref} if ref else None
        data = await self._get(f"/repos/{owner}/{repo}/contents/{encoded}".rstrip("/"), params)
        if not isinstance(data, list):
            raise GitHubError("To jest plik, nie katalog", 400)
        entries = []
        for item in data:
            if not isinstance(item, dict):
                continue
            entries.append(
                {
                    "name": item.get("name"),
                    "path": item.get("path"),
                    "type": item.get("type"),
                    "size": item.get("size"),
                    "sha": item.get("sha"),
                    "download_url": item.get("download_url"),
                }
            )
        entries.sort(key=lambda item: (item.get("type") != "dir", (item.get("name") or "").lower()))
        return entries

    async def file(self, owner: str, repo: str, path: str, ref: str = "") -> dict[str, Any]:
        owner = validate_owner(owner)
        repo = validate_owner(repo, "repozytorium")
        path = validate_path(path)
        if not path:
            raise GitHubError("Podaj ścieżkę pliku", 400)
        if any(path.lower().endswith(ext) for ext in BINARY_EXT):
            raise GitHubError("Podgląd plików binarnych jest wyłączony", 400)
        ref = validate_ref(ref)
        encoded = "/".join(quote(part, safe="") for part in path.split("/"))
        params = {"ref": ref} if ref else None
        data = await self._get(f"/repos/{owner}/{repo}/contents/{encoded}", params)
        if not isinstance(data, dict) or data.get("type") != "file":
            raise GitHubError("Nie znaleziono pliku", 404)
        if data.get("encoding") != "base64" or not isinstance(data.get("content"), str):
            raise GitHubError("GitHub nie zwrócił treści pliku", 502)
        try:
            raw = base64.b64decode(data["content"], validate=False)
        except (binascii.Error, ValueError) as exc:
            raise GitHubError("Nie udało się zdekodować pliku", 502) from exc
        if b"\x00" in raw[:4096]:
            raise GitHubError("To wygląda na plik binarny", 400)
        text = raw.decode("utf-8", errors="replace")
        truncated = len(text) > MAX_FILE_CHARS
        return {
            "name": data.get("name"),
            "path": data.get("path"),
            "sha": data.get("sha"),
            "size": data.get("size"),
            "text": text[:MAX_FILE_CHARS],
            "truncated": truncated,
        }


def _error_from_response(response: httpx.Response) -> GitHubError:
    status = response.status_code
    if status == 401:
        return GitHubError("Token GitHub jest nieprawidłowy", 401)
    if status == 403:
        remaining = response.headers.get("x-ratelimit-remaining")
        if remaining == "0":
            return GitHubError("Limit GitHub API został wyczerpany", 429)
        return GitHubError("Brak dostępu do tego repozytorium", 403)
    if status == 404:
        return GitHubError("Nie znaleziono repozytorium lub pliku", 404)
    if status == 429:
        return GitHubError("GitHub ogranicza zapytania; spróbuj później", 429)
    return GitHubError("GitHub API zwróciło błąd", 502)
