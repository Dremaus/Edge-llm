from __future__ import annotations

import json

import pytest

from app.citations import CitationError, parse_structured

ALLOWED = {"SP-OPIS", "SP-KARTA", "OSK-M-2026-11"}


def payload(**kwargs) -> str:
    data = {"answer": "Odpowiedź.", "citations": [], "confidence": "high", "notices": []}
    data.update(kwargs)
    return json.dumps(data, ensure_ascii=False)


def test_citations_as_list_still_work():
    parsed = parse_structured(payload(citations=["SP-OPIS"]), ALLOWED)
    assert parsed["citations"] == ["SP-OPIS"]


def test_citations_as_single_string():
    parsed = parse_structured(payload(citations="SP-OPIS"), ALLOWED)
    assert parsed["citations"] == ["SP-OPIS"]


def test_citations_as_comma_separated_string():
    parsed = parse_structured(payload(citations="SP-OPIS, SP-KARTA"), ALLOWED)
    assert parsed["citations"] == ["SP-OPIS", "SP-KARTA"]


def test_citations_as_semicolon_string_with_quotes_and_brackets():
    parsed = parse_structured(payload(citations='["SP-OPIS"; \'SP-KARTA\']'), ALLOWED)
    assert parsed["citations"] == ["SP-OPIS", "SP-KARTA"]


def test_citations_separated_by_spaces():
    parsed = parse_structured(payload(citations="SP-OPIS SP-KARTA"), ALLOWED)
    assert parsed["citations"] == ["SP-OPIS", "SP-KARTA"]


def test_string_citation_deduplicates_and_trims():
    parsed = parse_structured(payload(citations=" SP-OPIS , SP-OPIS ,, "), ALLOWED)
    assert parsed["citations"] == ["SP-OPIS"]


def test_unknown_citation_in_string_is_rejected():
    with pytest.raises(CitationError) as error:
        parse_structured(payload(citations="SP-OPIS, WYMYSŁ"), ALLOWED)
    assert error.value.code == "invalid_citation"


def test_citations_wrong_type_is_rejected():
    with pytest.raises(CitationError) as error:
        parse_structured(payload(citations={"id": "SP-OPIS"}), ALLOWED)
    assert error.value.code == "invalid_response"


def test_list_with_non_string_is_rejected():
    with pytest.raises(CitationError) as error:
        parse_structured(payload(citations=["SP-OPIS", 3]), ALLOWED)
    assert error.value.code == "invalid_response"


def test_empty_string_citations_mean_no_citations():
    parsed = parse_structured(payload(citations=""), ALLOWED)
    assert parsed["citations"] == []


def test_fenced_json_is_accepted():
    text = "```json\n" + payload(citations="SP-OPIS") + "\n```"
    assert parse_structured(text, ALLOWED)["citations"] == ["SP-OPIS"]


def test_unknown_confidence_is_downgraded():
    parsed = parse_structured(payload(confidence="certain"), ALLOWED)
    assert parsed["confidence"] == "low"


def test_garbage_citations_token_is_repaired():
    # Dokładny kształt z serwispro-23: poprawny answer, bezcudzysłowowa wartość citations.
    text = '{"answer": "brak danych", "citations": মাটিতে, "confidence": "low", "notices": []}'
    parsed = parse_structured(text, ALLOWED)
    assert parsed["answer"] == "brak danych"
    assert parsed["citations"] == []


def test_repair_adds_notice():
    text = '{"answer": "brak danych", "citations": মাটিতে, "confidence": "low", "notices": []}'
    parsed = parse_structured(text, ALLOWED)
    assert "Cytaty nie zostały odczytane" in parsed["notices"]


def test_repair_keeps_valid_citations_string():
    text = '{"answer": "x", "citations": "SP-OPIS", "confidence": "low", "notices": []}'
    assert parse_structured(text, ALLOWED)["citations"] == ["SP-OPIS"]
