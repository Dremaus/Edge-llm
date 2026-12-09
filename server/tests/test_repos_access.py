"""Repozytoria GitHub tylko dla urządzenia właściciela z zakresem `repos`."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage


class FakeGithub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    async def repos(self, limit: int):
        self.calls.append(("repos", (limit,)))
        return [{"full_name": "owner/repo", "private": True}]

    async def tree(self, owner: str, repo: str, path: str, ref: str):
        self.calls.append(("tree", (owner, repo, path, ref)))
        return [{"name": "README.md", "type": "file"}]

    async def file(self, owner: str, repo: str, path: str, ref: str):
        self.calls.append(("file", (owner, repo, path, ref)))
        return {"name": path, "text": "hello", "size": 5}


class FakeLLM:
    async def complete(self, model, messages, **params):
        return "ok"

    async def stream(self, model, messages, **params):
        yield b"data: [DONE]\n\n"

    async def list_models(self):
        return []


def make(scopes=(), service: bool = False, user: str = "owner-login"):
    tokens = TokenStore()
    if service:
        record, token = tokens.create_service("chat-app", "Chat", ["chat"])
    else:
        record, token = tokens.create("Telefon", scopes=scopes)
    github = FakeGithub()
    settings = Settings(
        provider="ollama",
        main_model="m",
        router_model="m",
        github_user=user,
        github_token="",
    )
    app = create_app(
        settings,
        FakeLLM(),
        tokens,
        PairingManager(tokens),
        Storage(),
        github=github,
    )
    return TestClient(app), {"Authorization": f"Bearer {token}"}, tokens, record, github


ENDPOINTS = [
    "/v1/github/status",
    "/v1/github/repos",
    "/v1/github/repos/owner/repo/tree",
    "/v1/github/repos/owner/repo/file?path=README.md",
]


def test_device_without_scope_gets_403_on_every_github_endpoint_and_no_client_calls():
    client, headers, _, _, github = make()
    for path in ENDPOINTS:
        response = client.get(path, headers=headers)
        assert response.status_code == 403, path
        assert response.json() == {
            "error": "Repozytoria są dostępne tylko dla właściciela",
            "code": "repos_forbidden",
        }
    assert github.calls == []
    status = client.get("/v1/github/status", headers=headers)
    assert "owner-login" not in status.text


def test_device_with_scope_gets_200_and_uses_github_client():
    client, headers, _, _, github = make(scopes=("repos",))
    for path in ENDPOINTS:
        response = client.get(path, headers=headers)
        assert response.status_code == 200, (path, response.text)
    assert [call[0] for call in github.calls] == ["repos", "tree", "file"]
    assert client.get("/v1/github/status", headers=headers).json()["allowed"] is True


def test_service_token_is_still_denied():
    client, headers, _, _, github = make(service=True)
    response = client.get("/v1/github/status", headers=headers)
    assert response.status_code == 403
    assert github.calls == []


def test_grant_and_revoke_scope_work_immediately():
    client, headers, tokens, record, github = make()
    assert client.get("/v1/github/status", headers=headers).status_code == 403
    assert tokens.grant(record.id, "repos") is True
    assert client.get("/v1/github/status", headers=headers).status_code == 200
    assert tokens.revoke_scope(record.id, "repos") is True
    assert client.get("/v1/github/status", headers=headers).status_code == 403


def test_pairing_code_can_grant_repos_scope(tmp_path: Path):
    tokens = TokenStore()
    manager = PairingManager(tokens, tmp_path / "pairing.json")
    code, _ = manager.new_code(scopes=["repos"])
    device_id, token, _ = manager.redeem(code, "Telefon właściciela")
    record = tokens.verify(token)
    assert record is not None
    assert record.id == device_id
    assert record.scopes == ["repos"]


def test_old_tokens_file_without_scopes_loads_as_empty(tmp_path: Path, capsys):
    path = tmp_path / "tokens.json"
    path.write_text(
        json.dumps(
            {
                "tokens": [
                    {
                        "id": "abc12345",
                        "name": "stary telefon",
                        "sha256": "a" * 64,
                        "created": 1_700_000_000,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    if os.name == "posix":
        os.chmod(path, 0o600)
    store = TokenStore(path)
    record = store.list()[0]
    assert record.scopes == []
    assert record.kind == "device"
    assert store.grant(record.id, "repos") is True
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["tokens"][0]["scopes"] == ["repos"]
    assert list(tmp_path.glob(".tokens-*")) == []


def test_cli_list_shows_scope_but_never_hash_or_token(tmp_path: Path, monkeypatch, capsys):
    from app.security.tokens import _cli

    path = tmp_path / "tokens.json"
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(path))
    store = TokenStore(path)
    record, secret = store.create("Telefon", scopes=("repos",))
    capsys.readouterr()

    assert _cli(["list"]) == 0
    output = capsys.readouterr().out
    assert record.id in output
    assert "Telefon" in output
    assert "device" in output
    assert "repos" in output
    assert record.sha256 not in output
    assert secret not in output

    assert _cli(["revoke-scope", record.id, "repos"]) == 0
    assert _cli(["list"]) == 0
    assert "scopes=-" in capsys.readouterr().out

    assert _cli(["grant", record.id, "repos"]) == 0
    assert _cli(["list"]) == 0
    assert "repos" in capsys.readouterr().out

    assert _cli(["grant", "nieistnieje", "repos"]) == 1
    with pytest.raises(ValueError):
        store.grant(record.id, "admin")

def test_cli_pairing_new_with_repos_flag(tmp_path: Path, monkeypatch, capsys):
    from app.security.pairing import PairingManager, _cli
    from app.security.tokens import TokenStore

    tokens_path = tmp_path / "tokens.json"
    pairing_path = tmp_path / "pairing.json"
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(tokens_path))
    monkeypatch.setenv("EDGE_PAIRING_FILE", str(pairing_path))
    assert _cli(["new", "--repos"]) == 0
    output = capsys.readouterr().out
    code = next(
        line.split()[0]
        for line in output.splitlines()
        if len(line.split()) >= 2 and line.split()[0].count("-") == 2
    )
    manager = PairingManager(TokenStore(tokens_path), pairing_path)
    _, token, _ = manager.redeem(code, "Telefon właściciela")
    assert TokenStore(tokens_path).verify(token).scopes == ["repos"]
