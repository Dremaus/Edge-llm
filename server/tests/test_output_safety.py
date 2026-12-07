"""Naprawa złego JSON (jedna próba) i maskowanie sekretów w odpowiedzi."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.profiles import ProfileStore
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage


class ScriptedLLM:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.seen: list[list[dict[str, Any]]] = []

    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        self.seen.append(messages)
        return self.replies.pop(0)

    async def complete_usage(self, model: str, messages: list[dict[str, Any]], **params: Any):
        self.seen.append(messages)
        return self.replies.pop(0), {"prompt_tokens": 10, "completion_tokens": 5}

    def stream(self, model: str, messages: list[dict[str, Any]], **params: Any):
        yield b"data: [DONE]\n\n"

    async def list_models(self) -> list[str]:
        return []


def make(replies: list[str], *, structured: bool, tmp_path):
    app_profile = {
        "name": "Test",
        "system": "Odpowiadaj krótko.",
        "models": ["main"],
        "max_tokens": 200,
        "temperature": 0.1,
        "rate_per_min": 60,
        "daily_tokens": 100_000,
        "scopes": ["chat"],
        "structured": structured,
        "redact": True,
    }
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"apps": {"testapp": app_profile}}), encoding="utf-8")
    tokens = TokenStore()
    _, secret = tokens.create_service("testapp", "Test", ["chat"])
    llm = ScriptedLLM(replies)
    app = create_app(
        Settings(main_model="main", router_model="small", provider="ollama"),
        llm,
        tokens,
        PairingManager(tokens),
        Storage(),
        profiles=ProfileStore(path),
    )
    return TestClient(app), llm, {"Authorization": f"Bearer {secret}"}


def chat(client, headers, **body):
    body.setdefault("messages", [{"role": "user", "content": "Streść źródło"}])
    if "sources" not in body:
        body["sources"] = [{"id": "A", "text": "Źródło A"}]
    return client.post("/v1/chat/completions", headers=headers, json=body)


def valid(answer: str = "OK", citations: list[str] | None = None) -> str:
    return json.dumps(
        {
            "answer": answer,
            "citations": citations if citations is not None else ["A"],
            "confidence": "high",
            "notices": [],
        },
        ensure_ascii=False,
    )


def test_bad_json_is_repaired_once(tmp_path):
    client, llm, headers = make(["to nie jest json", valid("Naprawione")], structured=True, tmp_path=tmp_path)
    response = chat(client, headers)
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Naprawione"
    assert len(llm.seen) == 2


def test_repair_gives_up_after_one_retry(tmp_path):
    client, llm, headers = make(["złe", "nadal złe"], structured=True, tmp_path=tmp_path)
    response = chat(client, headers)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_response"
    assert len(llm.seen) == 2


def test_invalid_citation_is_not_retried(tmp_path):
    client, llm, headers = make([valid(citations=["Z"])], structured=True, tmp_path=tmp_path)
    response = chat(client, headers)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_citation"
    assert len(llm.seen) == 1


def test_secrets_are_masked_in_plain_answer(tmp_path):
    reply = "Klucz nvapi-ABCDEF1234567890 i password=hunter2"
    client, _, headers = make([reply], structured=False, tmp_path=tmp_path)
    response = chat(client, headers)
    content = response.json()["choices"][0]["message"]["content"]
    assert "nvapi-ABCDEF1234567890" not in content
    assert "hunter2" not in content
    assert "[SEKRET]" in content


def test_secrets_are_masked_in_structured_answer(tmp_path):
    reply = valid("Token oc_sk_ABCDEF1234567890 oraz gsk_ABCDEFGHIJKLMNOPQRSTUV")
    client, _, headers = make([reply], structured=True, tmp_path=tmp_path)
    response = chat(client, headers)
    content = response.json()["choices"][0]["message"]["content"]
    assert "oc_sk_ABCDEF1234567890" not in content
    assert "gsk_ABCDEFGHIJKLMNOPQRSTUV" not in content
    assert "[SEKRET]" in content


def test_normal_text_is_untouched(tmp_path):
    client, _, headers = make([valid("Zdawalność wyniosła 74%.")], structured=True, tmp_path=tmp_path)
    response = chat(client, headers)
    assert response.json()["choices"][0]["message"]["content"] == "Zdawalność wyniosła 74%."
