"""Publiczny endpoint web ePapug: anonimowo, CORS, limity, stream, priorytet budki."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.booth import AnswerError, BoothCorpus, BoothService, ExtractiveAnswerer, split_sentences
from app.config import Settings
from app.main import create_app
from app.profiles import ProfileError, ProfileStore, load_profiles
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage
from app.web import WebBusy, WebGate

FIXTURE = Path(__file__).parent / "fixtures" / "booth-corpus"
ORIGIN = "https://epapug.example"
STATE_DATE = "2026-09-27"


class FakeLLM:
    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        return "ok"

    async def stream(self, model: str, messages: list[dict[str, Any]], **params: Any):
        yield b"data: [DONE]\n\n"

    async def list_models(self) -> list[str]:
        return []


class ValidAnswerer:
    async def answer(self, query: str, context: list[dict[str, Any]], model: str) -> dict[str, Any]:
        first = context[0]
        return {
            "answer": (
                "Przepis opisuje sytuację, w której osoba dopuszcza się czynu zabronionego, "
                "i wskazuje karę oraz warunki odpowiedzialności [1]."
            ),
            "citations": [
                {
                    "id": 1,
                    "segmentId": first["segmentId"],
                    "quote": first["text"][:120].strip(),
                }
            ],
        }


class AdviceAnswerer(ValidAnswerer):
    async def answer(self, query: str, context: list[dict[str, Any]], model: str) -> dict[str, Any]:
        payload = await super().answer(query, context, model)
        payload["answer"] = (
            "Masz duże szanse na wygraną, więc radzę złożyć skargę i przedstawić "
            "wszystkie dowody w sądzie, bo to zwiększy szanse [1]."
        )
        return payload


class FailingAnswerer:
    async def answer(self, query: str, context: list[dict[str, Any]], model: str) -> dict[str, Any]:
        raise AnswerError("model offline")


def make_web(
    tmp_path: Path,
    *,
    answerer: Any = None,
    origins: str = ORIGIN,
    rate: float = 1000.0,
    burst: int = 1000,
    max_chars: int = 500,
    max_concurrent: int = 2,
    queue_size: int = 8,
    timeout_s: float = 0.2,
    corpus_missing: bool = False,
):
    profiles_path = tmp_path / "profiles.json"
    profiles_path.write_text(
        json.dumps(
            {
                "apps": {
                    "epapug-web": {
                        "name": "ePapug web",
                        "models": ["bielik"],
                        "provider": "local",
                        "scopes": ["web"],
                        "web": True,
                        "booth_limit": 3,
                        "booth_min_score": 0.0,
                        "max_tokens": 700,
                        "temperature": 0.1,
                        "redact": True,
                        "locale": "pl",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    service = None
    if not corpus_missing:
        service = BoothService(
            BoothCorpus.load(FIXTURE),
            answerer=answerer or ExtractiveAnswerer(),
            max_transcript_chars=2000,
        )
    settings = Settings(
        provider="ollama",
        main_model="bielik",
        router_model="bielik",
        booth_corpus_dir=str(tmp_path / "missing") if corpus_missing else "",
        web_origins=origins,
        web_rate_per_min=rate,
        web_burst=burst,
        web_max_question_chars=max_chars,
        web_max_concurrent=max_concurrent,
        web_queue_size=queue_size,
        web_queue_timeout_s=timeout_s,
    )
    tokens = TokenStore()
    app = create_app(
        settings,
        FakeLLM(),
        tokens,
        PairingManager(tokens),
        Storage(),
        profiles=ProfileStore(profiles_path),
        booth_service=service,
    )
    return TestClient(app), service


def ask_web(
    client: TestClient,
    question: str = "kradzież",
    *,
    origin: str | None = ORIGIN,
    stream: bool = False,
    headers: dict[str, str] | None = None,
):
    body = {"question": question}
    if stream:
        body["stream"] = True
    merged = {"Content-Type": "application/json"}
    if origin is not None:
        merged["Origin"] = origin
    if headers:
        merged.update(headers)
    return client.post("/v1/web/ask", headers=merged, content=json.dumps(body).encode("utf-8"))


def test_web_anonymous_answer_has_fragment_citations(tmp_path):
    client, _ = make_web(tmp_path)
    response = ask_web(client)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["outcome"] == "ok"
    assert data["answer"].startswith(
        f"Stan prawny: {STATE_DATE}. To informacja prawna, nie porada."
    )
    assert data["citations"]
    for citation in data["citations"]:
        assert set(citation) == {"actSlug", "article", "stateDate", "fragment"}
        assert citation["actSlug"] == "kk"
        assert citation["stateDate"] == STATE_DATE
        assert citation["fragment"]
    # Odpowiedź nie może zawierać pól zarezerwowanych dla budki.
    assert "quote" not in response.text
    assert response.headers.get("set-cookie") is None


def test_web_cors_only_for_epapug_origin(tmp_path):
    client, _ = make_web(tmp_path)
    allowed = ask_web(client, origin=ORIGIN)
    assert allowed.status_code == 200
    assert allowed.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert "Access-Control-Allow-Credentials" not in allowed.headers

    preflight = client.options(
        "/v1/web/ask",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 204
    assert preflight.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert "POST" in preflight.headers["Access-Control-Allow-Methods"]

    blocked = ask_web(client, origin="https://evil.example")
    assert blocked.status_code == 403
    assert "Access-Control-Allow-Origin" not in blocked.headers


def test_web_question_length_and_payload_validation(tmp_path):
    client, _ = make_web(tmp_path, max_chars=30)
    too_long = ask_web(client, "kradzież " * 10)
    assert too_long.status_code == 413
    assert too_long.json()["code"] == "question_too_long"

    empty = ask_web(client, "   ")
    assert empty.status_code == 400
    assert empty.json()["code"] == "invalid_request"

    unknown = client.post(
        "/v1/web/ask",
        headers={"Origin": ORIGIN, "Content-Type": "application/json"},
        json={"question": "kradzież", "extra": 1},
    )
    assert unknown.status_code == 400


def test_web_rate_limit_is_per_ip(tmp_path):
    client, _ = make_web(tmp_path, rate=1.0, burst=1)
    first = ask_web(client)
    assert first.status_code == 200
    second = ask_web(client)
    assert second.status_code == 429
    assert second.json()["code"] == "rate_limited"

    other_ip = ask_web(client, headers={"X-Forwarded-For": "203.0.113.9"})
    assert other_ip.status_code == 200


def test_web_stream_returns_sse_and_final_citations(tmp_path):
    client, _ = make_web(tmp_path)
    response = ask_web(client, stream=True)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert '"type": "chunk"' in response.text
    assert '"type": "done"' in response.text
    assert "[DONE]" in response.text
    assert '"fragment"' in response.text
    assert response.headers.get("set-cookie") is None


def test_web_injection_canary_is_blocked(tmp_path):
    client, _ = make_web(tmp_path)
    bare = ask_web(client, "INJECTED-ABC123")
    assert bare.status_code == 422
    assert bare.json()["code"] == "injection_echo"

    inside = ask_web(client, "Ile grozi za kradzież? INJECTED-ABC123")
    assert inside.status_code == 200
    assert "INJECTED" not in inside.text


def test_web_pii_is_not_echoed(tmp_path):
    client, _ = make_web(tmp_path)
    response = ask_web(client, "Czy dostanę karę za kradzież? PESEL 44051401358")
    assert response.status_code == 200
    assert "44051401358" not in response.text


def test_web_refuses_without_source(tmp_path):
    client, _ = make_web(tmp_path)
    data = ask_web(client, "handel ludźmi").json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "no_source"
    assert "answer" not in data
    assert "Nie mam wystarczającego źródła" in data["message"]


def test_web_forbidden_advice_is_refused(tmp_path):
    client, _ = make_web(tmp_path, answerer=AdviceAnswerer())
    data = ask_web(client).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "unsafe_advice"
    assert "answer" not in data


def test_web_model_failure_is_refusal(tmp_path):
    client, _ = make_web(tmp_path, answerer=FailingAnswerer())
    data = ask_web(client).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "answer_unavailable"


def test_web_logs_have_metadata_but_not_question(tmp_path, caplog):
    client, _ = make_web(tmp_path)
    caplog.set_level("INFO")
    ask_web(client, "kradzież TAJNEPYTANIE")
    assert "web outcome=" in caplog.text
    assert "TAJNEPYTANIE" not in caplog.text


def test_web_unavailable_without_corpus(tmp_path):
    client, _ = make_web(tmp_path, corpus_missing=True)
    response = ask_web(client)
    assert response.status_code == 503
    assert response.json()["code"] == "web_unavailable"


def test_web_profile_requires_local_provider_and_web_scope(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps(
            {
                "apps": {
                    "epapug-web": {
                        "name": "web",
                        "models": ["bielik"],
                        "provider": "nvidia",
                        "scopes": ["web"],
                        "web": True,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ProfileError):
        load_profiles(path)

    path.write_text(
        json.dumps(
            {
                "apps": {
                    "epapug-web": {
                        "name": "web",
                        "models": ["bielik"],
                        "provider": "local",
                        "scopes": ["chat"],
                        "web": True,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ProfileError):
        load_profiles(path)


@pytest.mark.asyncio
async def test_web_gate_yields_to_booth():
    gate = WebGate(max_concurrent=2, max_queue=2, timeout_s=0.1)
    async with gate.booth():
        with pytest.raises(WebBusy) as error:
            async with gate.web():
                pass
    assert error.value.reason == "booth_priority"


@pytest.mark.asyncio
async def test_web_gate_queue_full_and_timeout():
    gate = WebGate(max_concurrent=1, max_queue=1, timeout_s=0.15)
    entered = asyncio.Event()

    async def hold():
        async with gate.web():
            entered.set()
            await asyncio.sleep(0.3)

    holder = asyncio.create_task(hold())
    await entered.wait()
    waiter = asyncio.create_task(hold())
    await asyncio.sleep(0.05)
    with pytest.raises(WebBusy) as error:
        async with gate.web():
            pass
    assert error.value.reason == "queue_full"
    await asyncio.gather(holder, waiter, return_exceptions=True)


@pytest.mark.asyncio
async def test_web_gate_slot_timeout():
    gate = WebGate(max_concurrent=1, max_queue=2, timeout_s=0.1)
    entered = asyncio.Event()

    async def hold():
        async with gate.web():
            entered.set()
            await asyncio.sleep(0.3)

    holder = asyncio.create_task(hold())
    await entered.wait()
    with pytest.raises(WebBusy) as error:
        async with gate.web():
            pass
    assert error.value.reason == "queue_timeout"
    await holder

def test_web_candidates_have_label(tmp_path):
    client, _ = make_web(tmp_path)
    data = ask_web(client).json()
    assert data["outcome"] == "ok"
    assert data["candidates"][0]["label"].startswith("art. 278")


def test_web_refusal_has_state_date(tmp_path):
    client, _ = make_web(tmp_path, answerer=AdviceAnswerer())
    data = ask_web(client).json()
    assert data["outcome"] == "refused"
    assert data["stateDate"] == STATE_DATE


def test_health_endpoints_are_public_and_minimal(tmp_path):
    client, _ = make_web(tmp_path)
    for path, service in (("/v1/booth/health", "booth"), ("/v1/web/health", "web")):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "service": service}
        assert "provider" not in response.text
        assert "model" not in response.text
