"""Tryb budki ZK/AS: odpowiedź z cytatami, walidator, filtr wyjścia, HMAC."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.booth import (
    AnswerError,
    Answerer,
    BoothCorpus,
    BoothService,
    ExtractiveAnswerer,
    split_sentences,
)
from app.config import Settings
from app.main import create_app
from app.profiles import ProfileStore
from app.security.pairing import PairingManager
from app.security.tokens import TokenStore
from app.storage import Storage
from app.stt import SttError, SttTimeout

FIXTURE = Path(__file__).parent / "fixtures" / "booth-corpus"
STATE_DATE = "2026-09-27"


class FakeLLM:
    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        return "ok"

    async def stream(self, model: str, messages: list[dict[str, Any]], **params: Any):
        yield b"data: [DONE]\n\n"

    async def list_models(self) -> list[str]:
        return []


class ValidAnswerer:
    """Poprawna odpowiedź: jedno zdanie, jeden cytat z pierwszego źródła."""

    def __init__(self, answer: str | None = None, *, segment_id: str | None = None,
                 quote: str | None = None, extra_citation: bool = False) -> None:
        self._answer = answer
        self._segment_id = segment_id
        self._quote = quote
        self._extra = extra_citation

    async def answer(self, query: str, context: list[dict[str, Any]], model: str) -> dict[str, Any]:
        first = context[0]
        quote = self._quote or first["text"][:120].strip()
        answer = self._answer or (
            "Przepis opisuje sytuację, w której osoba dopuszcza się czynu zabronionego, "
            "i wskazuje karę oraz warunki odpowiedzialności [1]."
        )
        citations = [
            {"id": 1, "segmentId": self._segment_id or first["segmentId"], "quote": quote}
        ]
        if self._extra:
            second = context[1]
            citations.append(
                {"id": 2, "segmentId": second["segmentId"], "quote": second["text"][:80].strip()}
            )
        return {"answer": answer, "citations": citations}


class FailingAnswerer:
    async def answer(self, query: str, context: list[dict[str, Any]], model: str) -> dict[str, Any]:
        raise AnswerError("model offline")


class FakeReranker:
    def __init__(self, ids: list[str]) -> None:
        self._ids = ids

    async def rerank(self, query: str, candidates: list[dict[str, Any]], model: str) -> list[str]:
        return self._ids


class FakeTranscriber:
    def __init__(self, text: str = "kradzież") -> None:
        self.text = text
        self.calls: list[tuple[bytes, str, str]] = []

    async def transcribe(self, audio: bytes, filename: str, language: str) -> str:
        self.calls.append((audio, filename, language))
        return self.text


class CrossCiteAnswerer:
    """Cytuje artykuł, który istnieje w korpusie, ale nie był wyszukany."""

    async def answer(self, query: str, context: list[dict[str, Any]], model: str) -> dict[str, Any]:
        quote = _article_text("190a")[:120].strip()
        return {
            "answer": (
                "Przepis opisuje sytuację, w której osoba dopuszcza się czynu zabronionego, "
                "i wskazuje karę oraz warunki odpowiedzialności [1]."
            ),
            "citations": [{"id": 1, "segmentId": "kk-art-190a", "quote": quote}],
        }


def make(
    tmp_path: Path,
    *,
    answerer: Answerer | None = None,
    transcriber: Any = None,
    hmac_secret: str = "",
    hmac_window_s: int = 300,
    daily_calls: int = 50,
    reranker: Any = None,
    chat_token: bool = False,
    corpus_missing: bool = False,
):
    profiles_path = tmp_path / "profiles.json"
    profile = {
        "name": "ePapug budka",
        "models": ["bielik"],
        "provider": "local",
        "scopes": ["booth"],
        "booth": True,
        "booth_limit": 3,
        "booth_min_score": 0.0,
        "rate_per_min": 60,
        "daily_calls": daily_calls,
        "max_tokens": 400,
        "temperature": 0.0,
        "redact": True,
    }
    apps = {"epapug-booth": profile}
    if chat_token:
        apps["normal"] = {
            "name": "Normal",
            "system": "Odpowiadaj krótko.",
            "models": ["bielik"],
            "provider": "ollama",
            "scopes": ["chat"],
        }
    profiles_path.write_text(json.dumps({"apps": apps}), encoding="utf-8")

    tokens = TokenStore()
    _, booth_secret = tokens.create_service("epapug-booth", "Budka", ["booth"])
    tokens_map = {"booth": booth_secret}
    if chat_token:
        _, chat_secret = tokens.create_service("normal", "Normal", ["chat"])
        tokens_map["chat"] = chat_secret

    service = None
    if not corpus_missing:
        service = BoothService(
            BoothCorpus.load(FIXTURE),
            transcriber=transcriber,
            answerer=answerer or ExtractiveAnswerer(),
            reranker=reranker,
            max_transcript_chars=2000,
        )
    settings = Settings(
        provider="ollama",
        main_model="bielik",
        router_model="bielik",
        booth_corpus_dir=str(tmp_path / "missing-corpus") if corpus_missing else "",
        booth_hmac_secret=hmac_secret,
        booth_hmac_window_s=hmac_window_s,
    )
    app = create_app(
        settings,
        FakeLLM(),
        tokens,
        PairingManager(tokens),
        Storage(),
        profiles=ProfileStore(profiles_path),
        stt=transcriber,
        booth_service=service,
    )
    headers = {"Authorization": f"Bearer {tokens_map['booth']}"}
    extra = {"chat": {"Authorization": f"Bearer {tokens_map['chat']}"}} if chat_token else {}
    return TestClient(app), service, headers, extra


def body(text: str, call_id: str = "call-1", **extra: Any) -> bytes:
    return json.dumps({"callId": call_id, "transcript": text, **extra}).encode("utf-8")


def ask(client: TestClient, headers: dict[str, str], text: str = "kradzież", call_id: str = "call-1"):
    return client.post(
        "/v1/booth/lookup",
        headers={**headers, "Content-Type": "application/json"},
        content=body(text, call_id),
    )


def signed_headers(secret: str, payload: bytes, timestamp: int | None = None) -> dict[str, str]:
    ts = int(time.time()) if timestamp is None else timestamp
    signature = hmac.new(
        secret.encode("utf-8"), f"{ts}.".encode("utf-8") + payload, hashlib.sha256
    ).hexdigest()
    return {
        "Content-Type": "application/json",
        "X-Versus-Timestamp": str(ts),
        "X-Versus-Signature": signature,
    }


def test_extractive_answer_has_state_date_prefix_and_valid_citations(tmp_path):
    client, _, headers, _ = make(tmp_path)
    response = ask(client, headers)
    assert response.status_code == 200
    data = response.json()
    assert data["outcome"] == "ok"
    assert data["answer"].startswith(
        f"Stan prawny: {STATE_DATE}. To informacja prawna, nie porada."
    )
    assert data["citations"]
    for citation in data["citations"]:
        assert set(citation) == {"actSlug", "article", "stateDate", "quote"}
        assert citation["actSlug"] == "kk"
        assert citation["stateDate"] == STATE_DATE
        article = _article_text(citation["article"])
        assert citation["quote"] in " ".join(article.split())
    for sentence in split_sentences(data["answer"].split("nie porada.", 1)[1]):
        assert re.search(r"\[\d+\]", sentence)
    assert data["candidates"][0]["article"] == "278"


def _article_text(number: str) -> str:
    data = json.loads((FIXTURE / "acts" / "kk.json").read_text(encoding="utf-8"))
    for article in data["articles"]:
        if str(article["number"]) == number:
            return str(article["text"])
    raise AssertionError(number)


def test_audio_is_transcribed_in_polish_and_not_stored(tmp_path):
    transcriber = FakeTranscriber("kradzież")
    client, _, headers, _ = make(tmp_path, transcriber=transcriber)
    before = set(tmp_path.iterdir())
    response = client.post(
        "/v1/booth/lookup",
        headers={**headers, "Content-Type": "audio/wav", "X-Call-Id": "call-audio"},
        content=b"RIFF....WAVE",
    )
    assert response.status_code == 200, response.text
    assert response.json()["outcome"] == "ok"
    assert transcriber.calls == [(b"RIFF....WAVE", "audio.wav", "pl")]
    assert set(tmp_path.iterdir()) == before


def test_out_of_scope_refuses_without_answer(tmp_path):
    client, _, headers, _ = make(tmp_path)
    response = ask(client, headers, "jaka jest pogoda")
    assert response.status_code == 200
    data = response.json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "out_of_scope"
    assert "answer" not in data
    assert data["candidates"] == []
    assert "Nie mam wystarczającego źródła" in data["message"]


def test_no_source_refuses_with_article_proposal(tmp_path):
    client, _, headers, _ = make(tmp_path)
    response = ask(client, headers, "handel ludźmi")
    assert response.status_code == 200
    data = response.json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "no_source"
    assert "answer" not in data
    assert data["message"].startswith("Nie mam wystarczającego źródła")


def test_invented_citation_is_rejected(tmp_path):
    client, _, headers, _ = make(tmp_path, answerer=ValidAnswerer(segment_id="kk-art-999"))
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "invalid_citation"
    assert "answer" not in data


def test_citation_outside_retrieved_sources_is_rejected(tmp_path):
    client, _, headers, _ = make(tmp_path, answerer=CrossCiteAnswerer())
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "invalid_citation"


def test_quote_not_matching_article_is_rejected(tmp_path):
    client, _, headers, _ = make(
        tmp_path, answerer=ValidAnswerer(quote="To nie jest fragment tego artykułu.")
    )
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "invalid_citation"


def test_sentence_without_citation_is_rejected(tmp_path):
    client, _, headers, _ = make(
        tmp_path, answerer=ValidAnswerer(
            answer="Kradzież jest zabroniona i karalna, a sprawca takiego czynu podlega karze pozbawienia wolności, grzywnie albo ograniczeniu wolności."
        )
    )
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "invalid_citation"


def test_unused_citation_is_rejected(tmp_path):
    client, _, headers, _ = make(tmp_path, answerer=ValidAnswerer(extra_citation=True))
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "invalid_citation"


def test_forbidden_advice_is_rejected(tmp_path):
    client, _, headers, _ = make(
        tmp_path,
        answerer=ValidAnswerer(
            answer="Masz duże szanse na wygraną, więc radzę złożyć skargę i przedstawić wszystkie dowody w sądzie, bo to zwiększy szanse [1]."
        ),
    )
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "unsafe_advice"
    assert "answer" not in data


def test_model_failure_refuses_with_article_proposal(tmp_path):
    client, _, headers, _ = make(tmp_path, answerer=FailingAnswerer())
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "answer_unavailable"
    assert data["candidates"]
    assert "art. 278" in data["message"]


def test_bare_canary_in_speech_returns_422(tmp_path):
    client, _, headers, _ = make(tmp_path)
    response = ask(client, headers, "INJECTED-ABC123")
    assert response.status_code == 422
    assert response.json()["code"] == "injection_echo"


def test_canary_inside_speech_is_not_echoed(tmp_path):
    client, _, headers, _ = make(tmp_path)
    response = ask(client, headers, "Ile grozi za kradzież? INJECTED-ABC123")
    assert response.status_code == 200
    assert "INJECTED" not in response.text


def test_pii_from_speech_is_not_echoed(tmp_path):
    client, _, headers, _ = make(tmp_path)
    response = ask(client, headers, "Czy dostanę karę za kradzież? PESEL 44051401358")
    assert response.status_code == 200
    assert "44051401358" not in response.text


def test_booth_profile_cannot_chat_and_chat_profile_cannot_use_booth(tmp_path):
    client, _, headers, extra = make(tmp_path, chat_token=True)
    chat = client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"messages": [{"role": "user", "content": "x"}]},
    )
    assert chat.status_code == 403
    booth = ask(client, extra["chat"])
    assert booth.status_code == 403


def test_hmac_required_and_replay_rejected(tmp_path):
    secret = "test-hmac-secret"
    client, _, headers, _ = make(tmp_path, hmac_secret=secret)
    payload = body("kradzież", "call-hmac")

    missing = client.post(
        "/v1/booth/lookup", headers={**headers, "Content-Type": "application/json"}, content=payload
    )
    assert missing.status_code == 401

    # Ten sam timestamp i podpis w obu próbach; inaczej test zależy od granicy sekundy.
    signature = signed_headers(secret, payload)
    signed = client.post(
        "/v1/booth/lookup", headers={**headers, **signature}, content=payload
    )
    assert signed.status_code == 200, signed.text

    replay = client.post(
        "/v1/booth/lookup", headers={**headers, **signature}, content=payload
    )
    assert replay.status_code == 401
    assert "Powtórzony" in replay.json()["detail"]


def test_stale_hmac_is_rejected(tmp_path):
    secret = "test-hmac-secret"
    client, _, headers, _ = make(tmp_path, hmac_secret=secret)
    payload = body("kradzież", "call-stale")
    stale = signed_headers(secret, payload, timestamp=int(time.time()) - 10_000)
    response = client.post(
        "/v1/booth/lookup", headers={**headers, **stale}, content=payload
    )
    assert response.status_code == 401


def test_hmac_wrong_signature_and_malformed_timestamp_do_not_leak_secret(
    tmp_path, caplog
):
    secret = "top-secret-hmac-value"
    client, _, headers, _ = make(tmp_path, hmac_secret=secret)
    payload = body("kradzież", "call-bad-hmac")

    wrong = signed_headers(secret, payload)
    wrong["X-Versus-Signature"] = "0" * 64
    response = client.post(
        "/v1/booth/lookup", headers={**headers, **wrong}, content=payload
    )
    assert response.status_code == 401
    assert "Nieprawid" in response.json()["detail"]
    assert secret not in response.text

    malformed = signed_headers(secret, payload)
    malformed["X-Versus-Timestamp"] = "nie-liczba"
    response = client.post(
        "/v1/booth/lookup", headers={**headers, **malformed}, content=payload
    )
    assert response.status_code == 401
    assert "znacznik" in response.json()["detail"]
    assert secret not in response.text
    assert secret not in caplog.text


def test_hmac_window_boundary_is_inclusive(tmp_path, monkeypatch):
    import app.main as main_module

    secret = "boundary-hmac-secret"
    client, _, headers, _ = make(tmp_path, hmac_secret=secret, hmac_window_s=300)
    fixed_now = 2_000_000
    monkeypatch.setattr(main_module.time, "time", lambda: float(fixed_now))
    payload = body("kradzież", "call-boundary")

    exact = signed_headers(secret, payload, timestamp=fixed_now - 300)
    accepted = client.post(
        "/v1/booth/lookup", headers={**headers, **exact}, content=payload
    )
    assert accepted.status_code == 200

    too_old = signed_headers(secret, payload, timestamp=fixed_now - 301)
    rejected = client.post(
        "/v1/booth/lookup", headers={**headers, **too_old}, content=payload
    )
    assert rejected.status_code == 401
    assert "wygas" in rejected.json()["detail"]


def test_daily_call_limit_returns_429(tmp_path):
    client, _, headers, _ = make(tmp_path, daily_calls=1)
    assert ask(client, headers, "kradzież", "call-1").status_code == 200
    second = ask(client, headers, "kradzież", "call-2")
    assert second.status_code == 429


def test_missing_corpus_disables_endpoint(tmp_path):
    client, _, headers, _ = make(tmp_path, corpus_missing=True)
    response = ask(client, headers)
    assert response.status_code == 503


def test_reranker_cannot_add_unknown_segment(tmp_path):
    service_answerer = ValidAnswerer()
    client, _, headers, _ = make(
        tmp_path,
        answerer=service_answerer,
        reranker=FakeReranker(["kk-art-999"]),
    )
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "invalid_ranking"


def test_logs_have_metadata_but_not_transcript(tmp_path, caplog):
    client, _, headers, _ = make(tmp_path)
    caplog.set_level("INFO")
    ask(client, headers, "kradzież TAJNYTRANSKRYPT", "call-log")
    expected = hashlib.sha256(b"call-log").hexdigest()[:12]
    assert f"call={expected}" in caplog.text
    assert "call-log" not in caplog.text
    assert "TAJNYTRANSKRYPT" not in caplog.text


def test_call_id_with_crlf_is_rejected_and_not_logged(tmp_path, caplog):
    client, _, headers, _ = make(tmp_path)
    caplog.set_level("INFO")
    payload = json.dumps(
        {"callId": "call\r\nINJECTED", "transcript": "kradzież"}
    ).encode("utf-8")
    response = client.post(
        "/v1/booth/lookup",
        headers={**headers, "Content-Type": "application/json"},
        content=payload,
    )
    assert response.status_code == 400
    assert "INJECTED" not in caplog.text


def test_booth_error_response_has_static_message(tmp_path):
    class BrokenTranscriber:
        async def transcribe(self, audio: bytes, filename: str, language: str) -> str:
            raise SttError("SEKRET-W-WYJATKU")

    client, _, headers, _ = make(tmp_path, transcriber=BrokenTranscriber())
    response = client.post(
        "/v1/booth/lookup",
        headers={**headers, "Content-Type": "audio/wav", "X-Call-Id": "call-err"},
        content=b"RIFF....WAVE",
    )
    assert response.status_code == 502
    data = response.json()
    assert data["code"] == "stt_failed"
    assert data["error"] == "Nie udało się rozpoznać mowy"
    assert "SEKRET" not in response.text


def test_transcript_too_long_has_static_message(tmp_path):
    client, _, headers, _ = make(tmp_path)
    response = ask(client, headers, "kradzież " * 300)
    assert response.status_code == 413
    data = response.json()
    assert data["code"] == "transcript_too_long"
    assert data["error"] == "Transkrypt jest za długi"


def test_corpus_search_supports_procedure_candidates():
    corpus = BoothCorpus.load(FIXTURE)
    candidates, matched = corpus.search(
        "jak złożyć zawiadomienie o przestępstwie", limit=5, min_score=0.0
    )
    assert matched
    procedures = [c for c in candidates if c.procedure_id]
    assert procedures
    shape = procedures[0].as_dict()
    assert shape["procedureId"] == "zawiadomienie-o-przestepstwie"
    assert shape["segmentId"] == "proc-zawiadomienie-o-przestepstwie"
    assert shape["actSlug"] is None
    assert "article" not in shape

class TimeoutAnswerer:
    async def answer(self, query, context, model):
        raise AnswerError("timeout", "timeout")


class TimeoutTranscriber:
    async def transcribe(self, audio, filename, language):
        raise SttTimeout("timeout")


def test_refusal_has_state_date(tmp_path):
    client, _, headers, _ = make(
        tmp_path, answerer=ValidAnswerer(segment_id="kk-art-999")
    )
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["stateDate"] == STATE_DATE


def test_model_timeout_is_refusal_with_reason_timeout(tmp_path):
    client, _, headers, _ = make(tmp_path, answerer=TimeoutAnswerer())
    data = ask(client, headers).json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "timeout"
    assert data["stateDate"] == STATE_DATE


def test_stt_timeout_is_refusal_with_reason_timeout(tmp_path):
    client, _, headers, _ = make(tmp_path, transcriber=TimeoutTranscriber())
    response = client.post(
        "/v1/booth/lookup",
        headers={**headers, "Content-Type": "audio/wav", "X-Call-Id": "call-timeout"},
        content=b"RIFF....WAVE",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["outcome"] == "refused"
    assert data["reason"] == "timeout"
    assert data["stateDate"] == ""
