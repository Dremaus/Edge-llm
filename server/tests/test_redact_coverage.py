"""Redakcja sekretów: nagłówki, URL, JSON, wielolinijkowe i unicode."""

from __future__ import annotations

import json

from app.security.redact import (
    _valid_iban,
    _valid_regon,
    mask_all,
    mask_content,
    mask_content_pii,
    mask_identifiers,
    mask_pii,
    mask_secrets,
    sanitize_canaries,
)


def test_authorization_headers_are_fully_masked():
    for value in (
        "Authorization: Basic dXNlcjpwYXNz",
        "Authorization: Bearer short",
        "Authorization: Digest username=abc",
        "Authorization: Bearer " + "A" * 40,
    ):
        masked = mask_secrets(value)
        assert masked.startswith("Authorization: ")
        assert "Basic" not in masked
        assert "Bearer" not in masked
        assert "dXNlcjpwYXNz" not in masked
        assert "[SEKRET]" in masked


def test_tokens_in_url_and_query_are_masked():
    text = (
        "https://x.test/cb?token=abc12345&access_token=def67890"
        "&api_key=key12345&refresh_token=ref12345"
    )
    masked = mask_secrets(text)
    for secret in ("abc12345", "def67890", "key12345", "ref12345"):
        assert secret not in masked
    assert masked.count("[SEKRET]") == 4

    device = "https://x.test/vs_" + "A" * 40
    assert "vs_" not in mask_secrets(device)
    assert "[SEKRET]" in mask_secrets(device)


def test_json_secrets_are_masked_and_quotes_are_preserved():
    raw = json.dumps(
        {
            "token": "abc12345",
            "password": "tajne123",
            "client_secret": "client12345",
            "authorization": "Basic dXNlcjpwYXNz",
            "nested": {"api_key": "key12345"},
        },
        ensure_ascii=False,
    )
    masked = mask_secrets(raw)
    data = json.loads(masked)
    assert data["token"] == "[SEKRET]"
    assert data["password"] == "[SEKRET]"
    assert data["client_secret"] == "[SEKRET]"
    assert data["authorization"] == "[SEKRET]"
    assert data["nested"]["api_key"] == "[SEKRET]"
    for secret in ("abc12345", "tajne123", "client12345", "dXNlcjpwYXNz", "key12345"):
        assert secret not in masked


def test_multiline_and_unicode_secrets_are_masked():
    text = (
        "Authorization: Basic dXNlcjpwYXNz\n"
        "token=abc12345\n"
        "hasło: zażółćgęślą\n"
        "{\"klucz\":\"ąćęłńóśźż12345\"}"
    )
    masked = mask_secrets(text)
    for secret in ("dXNlcjpwYXNz", "abc12345", "zażółćgęślą", "ąćęłńóśźż12345"):
        assert secret not in masked
    assert masked.count("[SEKRET]") == 4
    assert "\n" in masked


def test_content_helpers_cover_scalars_lists_and_parts():
    assert mask_content(123) == 123
    assert mask_content_pii(123) == 123

    content = [
        {"type": "text", "text": "token=abc12345"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAA"}},
        "goły tekst",
    ]
    masked = mask_content(content)
    assert masked[0]["text"] == "token=[SEKRET]"
    assert masked[1] == content[1]
    assert masked[2] == "goły tekst"

    pii = mask_content_pii([{"text": "PESEL 44051401350"}])
    assert pii[0]["text"] == "PESEL [PESEL]"


def test_empty_and_validator_edges():
    assert sanitize_canaries("") == ("", False)
    assert mask_identifiers("") == ""
    assert mask_pii("") == ""

    assert _valid_iban("PL00") is False
    assert _valid_iban("1" * 15) is False
    assert _valid_iban("PL00" + "!" * 12) is False
    assert _valid_regon("123") is False
    assert _valid_regon("12345678901234") is False

    assert mask_all("token=abc12345 i PESEL 44051401350") == (
        "token=[SEKRET] i PESEL [PESEL]"
    )
