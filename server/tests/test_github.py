from __future__ import annotations

import base64
import json

import httpx
import pytest

from app.github import GitHubClient, GitHubError


def client(handler, token="", **kwargs):
    return GitHubClient(
        token=token,
        user="Dremaus",
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


@pytest.mark.asyncio
async def test_public_repos_without_token():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json=[
                {
                    "id": 1,
                    "name": "Versus",
                    "full_name": "Dremaus/Versus",
                    "private": False,
                    "default_branch": "main",
                }
            ],
        )

    repos = await client(handler).repos()
    assert repos[0]["full_name"] == "Dremaus/Versus"
    assert "/users/Dremaus/repos" in seen["url"]
    assert seen["auth"] is None


@pytest.mark.asyncio
async def test_token_repos_and_auth_header():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json=[])

    await client(handler, token="ghp_test").repos()
    assert "/user/repos" in seen["url"]
    assert seen["auth"] == "Bearer ghp_test"


@pytest.mark.asyncio
async def test_tree_encodes_path_and_sorts_dirs():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(
            200,
            json=[
                {"name": "z.txt", "path": "dir/z.txt", "type": "file", "size": 1, "sha": "a"},
                {"name": "sub dir", "path": "dir/sub dir", "type": "dir", "size": 0, "sha": "b"},
            ],
        )

    entries = await client(handler).tree("Dremaus", "Versus", "dir")
    assert entries[0]["type"] == "dir"
    assert "dir" in seen["url"]


@pytest.mark.asyncio
async def test_file_decodes_and_truncates():
    text = "x" * 100_005

    def handler(request):
        return httpx.Response(
            200,
            json={
                "name": "a.txt",
                "path": "a.txt",
                "type": "file",
                "sha": "a",
                "size": len(text),
                "encoding": "base64",
                "content": base64.b64encode(text.encode()).decode() + "\n",
            },
        )

    result = await client(handler).file("Dremaus", "Versus", "a.txt")
    assert result["truncated"] is True
    assert len(result["text"]) == 100_000


@pytest.mark.asyncio
async def test_binary_and_traversal_rejected_without_request():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(500)

    c = client(handler)
    with pytest.raises(GitHubError):
        await c.file("Dremaus", "Versus", "logo.png")
    with pytest.raises(GitHubError):
        await c.tree("Dremaus", "Versus", "../etc")
    with pytest.raises(GitHubError):
        await c.tree("Dremaus/evil", "Versus")
    assert calls == []


@pytest.mark.asyncio
async def test_errors_are_mapped():
    def handler(request):
        return httpx.Response(401, json={"message": "Bad credentials"})

    with pytest.raises(GitHubError) as error:
        await client(handler, token="bad").repos()
    assert error.value.status_code == 401

    def rate(request):
        return httpx.Response(
            403,
            headers={"x-ratelimit-remaining": "0"},
            json={"message": "API rate limit exceeded"},
        )

    with pytest.raises(GitHubError) as error2:
        await client(rate).repos()
    assert error2.value.status_code == 429


@pytest.mark.asyncio
async def test_large_json_rejected():
    def handler(request):
        return httpx.Response(200, content=b"[" + b"0," * 1_100_000 + b"0]")

    with pytest.raises(GitHubError):
        await client(handler).repos()
