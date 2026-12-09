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
    redact_log_line,
    sanitize_canaries,
)
from app.security.tokens import DeviceToken, audit_line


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


def test_token_audit_line_passes_only_its_safe_shape():
    record = DeviceToken(
        id="a1b2c3d4",
        name="Telefon Witka",
        sha256="f" * 64,
        created=0,
        scopes=["repos"],
        source="pairing",
    )
    line = audit_line(
        "redeem", record.id, record.name, record.scopes, record.source
    )
    assert line == (
        'token-audit event=redeem id=a1b2c3d4 device="Telefon Witka" '
        "scopes=repos source=pairing"
    )
    assert redact_log_line(line) == line

    secret = "vs_" + "A" * 40
    dirty = DeviceToken(
        id="a1b2c3d4",
        name=f"Telefon token={secret}",
        sha256="f" * 64,
        created=0,
        scopes=[],
        source="cli-device",
    )
    dirty_line = audit_line(
        "redeem", dirty.id, dirty.name, dirty.scopes, dirty.source
    )
    assert secret not in dirty_line and "[SEKRET]" in dirty_line
    assert redact_log_line(dirty_line) == dirty_line

    # Linia z dodatkowym hashem albo sekretem nie jest bezpieczną linią audytu.
    extended = line + " sha256=" + "f" * 64
    assert redact_log_line(extended) != extended
    assert "f" * 64 not in redact_log_line(extended)
    assert secret not in redact_log_line(line + " code=" + secret)

    # Podrobiona linia z sekretem w nazwie urządzenia też jest maskowana.
    forged = (
        'token-audit event=redeem id=a1b2c3d4 device="Telefon '
        f'{secret}" scopes=repos source=pairing'
    )
    assert secret not in redact_log_line(forged)

    # Nazwa z nową linią nie rozbija linii audytu.
    escaped = audit_line(
        "redeem", "a1b2c3d4", "A\nB", [], ""
    )
    assert "\n" not in escaped and 'device="A\\nB"' in escaped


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
