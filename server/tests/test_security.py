"""Testy modułów bezpieczeństwa (bez zależności od FastAPI)."""

from __future__ import annotations

import json
import os
import re
import stat

import pytest

from app.security.ratelimit import FailureLockout, TokenBucket
from app.security.tokens import TokenStore
from app.security.redact import mask_all, mask_pii
from app.security.validation import (
    MAX_IMAGES,
    MAX_TOKENS_CAP,
    ValidationError,
    clean_messages,
    clean_params,
)


# --- tokeny -------------------------------------------------------------
def test_token_roundtrip_and_hash_only_on_disk(tmp_path):
    path = tmp_path / "tokens.json"
    store = TokenStore(path)
    record, secret = store.create("Telefon")
    assert store.verify(secret).id == record.id
    raw = path.read_text()
    assert secret not in raw  # na dysku tylko skrót
    assert json.loads(raw)["tokens"][0]["sha256"] == record.sha256
    if os.name == "posix":
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_wrong_and_malformed_tokens_rejected():
    store = TokenStore()
    _, secret = store.create("a")
    assert store.verify(secret[:-1] + ("A" if secret[-1] != "A" else "B")) is None
    assert store.verify("") is None
    assert store.verify("bez-prefiksu") is None
    assert store.verify("vs_" + "x" * 500) is None


def test_revoke_takes_effect_for_running_server(tmp_path):
    path = tmp_path / "tokens.json"
    server_view = TokenStore(path)
    record, secret = server_view.create("Telefon")
    # Unieważnienie z osobnego procesu (CLI) — serwer widzi je bez restartu.
    cli_view = TokenStore(path)
    assert cli_view.revoke(record.id)
    os.utime(path, (1, 1))  # wymuś inną datę modyfikacji niezależnie od rozdzielczości zegara
    assert server_view.verify(secret) is None


@pytest.mark.skipif(os.name == "nt", reason="Uprawnienia POSIX nie mapują się na Windows")
def test_refuses_world_readable_tokens_file(tmp_path):
    path = tmp_path / "tokens.json"
    path.write_text('{"tokens": []}')
    os.chmod(path, 0o644)
    with pytest.raises(PermissionError):
        TokenStore(path)


def test_create_does_not_clobber_cli_revoke(tmp_path):
    path = tmp_path / "tokens.json"
    server_view = TokenStore(path)
    first, secret = server_view.create("Telefon")
    cli_view = TokenStore(path)
    assert cli_view.revoke(first.id)
    os.utime(path, (1, 1))
    # Serwer tworzy nowy token ze swojej pamięci — unieważnienie musi przetrwać.
    server_view.create("Drugi")
    assert server_view.verify(secret) is None
    on_disk = {t["id"]: t for t in json.loads(path.read_text())["tokens"]}
    assert on_disk[first.id]["revoked"] is True


def test_service_token_scopes_are_validated_and_stored():
    store = TokenStore()
    with pytest.raises(ValueError):
        store.create_service("Bad Key", "x", ["chat"])
    with pytest.raises(ValueError):
        store.create_service("app", "x", ["admin"])
    with pytest.raises(ValueError):
        store.create_service("app", "x", [])
    record, secret = store.create_service("app", "Aplikacja", ["chat", "extract"])
    assert record.kind == "service" and record.app == "app"
    assert record.scopes == ["chat", "extract"]
    verified = store.verify(secret)
    assert verified is not None and verified.app == "app"


def test_cli_writes_token_to_0600_file_without_printing_secret(tmp_path, monkeypatch, capsys):
    from app.security.tokens import _cli

    tokens_path = tmp_path / "tokens.json"
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(tokens_path))
    assert _cli(["add", "Telefon"]) == 0
    output = capsys.readouterr().out
    files = list(tmp_path.glob("token-*.txt"))
    assert len(files) == 1
    secret = files[0].read_text(encoding="utf-8").strip()
    assert secret.startswith("vs_")
    assert secret not in output
    assert str(files[0]) in output
    record = TokenStore(tokens_path).verify(secret)
    assert record is not None and record.name == "Telefon"
    assert record.source == "cli-device"
    assert "źródło: cli-device" in output
    if os.name == "posix":
        assert stat.S_IMODE(os.stat(files[0]).st_mode) == 0o600


def test_cli_does_not_overwrite_existing_token_file(tmp_path, monkeypatch, capsys):
    from app.security.tokens import _cli

    tokens_path = tmp_path / "tokens.json"
    out = tmp_path / "token.txt"
    out.write_text("stary\n", encoding="utf-8")
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(tokens_path))
    assert _cli(["add", "Telefon", "--out", str(out)]) == 1
    assert out.read_text(encoding="utf-8") == "stary\n"
    output = capsys.readouterr().out
    assert "unieważniony" in output.lower()
    assert any(token.revoked for token in TokenStore(tokens_path).list())


def test_cli_service_token_goes_to_file_and_reports_scope(tmp_path, monkeypatch, capsys):
    from app.security.tokens import _cli

    tokens_path = tmp_path / "tokens.json"
    out = tmp_path / "service-token.txt"
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(tokens_path))
    assert (
        _cli(
            [
                "add-service",
                "signalsend",
                "SignalSend",
                "--scopes",
                "chat,extract",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    secret = out.read_text(encoding="utf-8").strip()
    assert secret not in output
    assert "aplikacja: signalsend" in output
    assert "zakresy: chat, extract" in output
    record = TokenStore(tokens_path).verify(secret)
    assert record is not None and record.app == "signalsend"
    assert record.scopes == ["chat", "extract"]
    assert record.source == "cli-service"
    assert "źródło: cli-service" in output


def test_cli_rejects_out_without_path(tmp_path, monkeypatch):
    from app.security.tokens import _cli

    tokens_path = tmp_path / "tokens.json"
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(tokens_path))
    assert _cli(["add", "Telefon", "--out"]) == 2
    assert TokenStore(tokens_path).list() == []


def test_device_scope_validation_and_missing_ids():
    store = TokenStore()
    with pytest.raises(ValueError):
        store.create("Telefon", scopes=["admin"])
    record, secret = store.create("Telefon", scopes=[" repos ", ""])
    assert record.scopes == ["repos"]

    assert store.grant("nieistnieje", "repos") is False
    assert store.revoke_scope("nieistnieje", "repos") is False
    assert store.revoke("nieistnieje") is False

    service, _ = store.create_service("app", "Aplikacja", ["chat"])
    assert store.grant(service.id, "repos") is False

    assert store.revoke_scope(record.id, "repos") is True
    assert TokenStore().verify(secret) is None  # inny, pusty store
    assert store.verify(secret) is not None
    assert record.scopes == []


def test_revoke_is_idempotent_and_hides_token():
    store = TokenStore()
    record, secret = store.create("Telefon")
    assert store.revoke(record.id) is True
    assert store.revoke(record.id) is True
    assert store.verify(secret) is None
    assert store.revoke_scope(record.id, "repos") is True


def test_save_failure_cleans_temp_and_keeps_old_file(tmp_path, monkeypatch):
    import app.security.tokens as token_module

    path = tmp_path / "tokens.json"
    store = TokenStore(path)
    store.create("Pierwszy")
    before = path.read_text(encoding="utf-8")

    def fail_replace(_src, _dst):
        raise OSError("disk full")

    monkeypatch.setattr(token_module.os, "replace", fail_replace)
    with pytest.raises(OSError):
        store.create("Drugi")
    assert path.read_text(encoding="utf-8") == before
    assert list(tmp_path.glob(".tokens-*")) == []


def test_cli_rejects_bad_token_arguments_without_writing_secret(
    tmp_path, monkeypatch, capsys
):
    from app.security.tokens import _cli

    path = tmp_path / "tokens.json"
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(path))
    record, _ = TokenStore(path).create("Telefon")

    assert _cli(["add"]) == 2
    assert _cli(["add-service", "app", "x", "--scopes"]) == 2
    assert _cli(["add-service", "app"]) == 2
    assert _cli(["add-service", "Bad Key", "x"]) == 2
    assert _cli(["grant", record.id, "admin"]) == 2
    assert _cli(["revoke", "nieistnieje"]) == 1
    assert _cli(["revoke-scope", "nieistnieje", "repos"]) == 1
    assert _cli(["nieznane"]) == 2
    assert "vs_" not in capsys.readouterr().out


def test_tokens_are_unique_and_long():
    store = TokenStore()
    secrets_ = {store.create(str(i))[1] for i in range(50)}
    assert len(secrets_) == 50
    assert all(len(s) >= 40 for s in secrets_)


def test_token_source_is_optional_but_validated():
    store = TokenStore()
    record, _ = store.create("Bez źródła")
    assert record.source == ""
    with pytest.raises(ValueError):
        store.create("Złe", source="api")
    with pytest.raises(ValueError):
        store.create_service("app", "Złe", ["chat"], source="api")


def test_old_tokens_file_without_source_reads_as_unknown(tmp_path, monkeypatch, capsys):
    from app.security.tokens import _cli

    path = tmp_path / "tokens.json"
    path.write_text(
        json.dumps(
            {
                "tokens": [
                    {
                        "id": "deadbeef",
                        "name": "Stary telefon",
                        "sha256": "a" * 64,
                        "created": 0,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    if os.name == "posix":
        os.chmod(path, 0o600)
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(path))

    record = TokenStore(path).list()[0]
    assert record.source == ""
    assert record.kind == "device" and record.scopes == []

    assert _cli(["list"]) == 0
    output = capsys.readouterr().out
    assert "source=?" in output
    assert "Stary telefon" in output
    assert record.sha256 not in output
    assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC[+-]\d{2}:\d{2}", output)


def test_list_shows_full_time_with_zone_and_source(tmp_path, monkeypatch, capsys):
    from app.security.tokens import _cli

    path = tmp_path / "tokens.json"
    monkeypatch.setenv("EDGE_TOKENS_FILE", str(path))
    assert _cli(["add", "Telefon"]) == 0
    capsys.readouterr()

    assert _cli(["list"]) == 0
    output = capsys.readouterr().out
    assert "source=cli-device" in output
    assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC[+-]\d{2}:\d{2}", output)
    on_disk = json.loads(path.read_text(encoding="utf-8"))["tokens"]
    assert on_disk[0]["source"] == "cli-device"


# --- maskowanie PII (faza 0.4) ------------------------------------------
PII_CASES = [
    ("44051401350", "[PESEL]"),
    ("5260250995", "[NIP]"),
    ("123456785", "[REGON]"),
    ("12345678500002", "[REGON]"),
    ("PL61109010140000071219812874", "[IBAN]"),
    ("+48 501 234 567", "[TELEFON]"),
    ("501-234-567", "[TELEFON]"),
    ("jan.kowalski@example.com", "[E-MAIL]"),
]


@pytest.mark.parametrize("raw,label", PII_CASES)
def test_mask_pii_each_pattern(raw, label):
    assert mask_pii(f"dane: {raw} koniec") == f"dane: {label} koniec"


@pytest.mark.parametrize(
    "raw",
    [
        "123456780",  # REGON z błędną sumą
        "PL00109010140000071219812874",  # IBAN z błędną sumą
        "123-456",  # za krótkie, nie telefon
    ],
)
def test_mask_pii_keeps_invalid_numbers(raw):
    text = f"dane: {raw} koniec"
    assert mask_pii(text) == text


def test_mask_pii_masks_invalid_pesel_by_pattern():
    # PESEL maskujemy po wzorcu 11 cyfr, nie po sumie kontrolnej.
    assert mask_pii("dane: 44051401358 koniec") == "dane: [PESEL] koniec"


def test_mask_pii_masks_invalid_nip_by_pattern():
    # NIP maskujemy po wzorcu 10 cyfr; suma kontrolna nie jest sprawdzana.
    assert mask_pii("dane: 5252441234 koniec") == "dane: [NIP] koniec"


def test_mask_all_keeps_secrets_and_pii():
    text = "klucz sk-proj-abcdefghijklmnopqrstuvwxyz012345, PESEL 44051401350"
    masked = mask_all(text)
    assert "sk-proj" not in masked and "[SEKRET]" in masked
    assert "44051401350" not in masked and "[PESEL]" in masked


# --- limity -------------------------------------------------------------
class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_token_bucket_limits_and_refills():
    clock = Clock()
    bucket = TokenBucket(rate_per_min=60, burst=3, clock=clock)
    assert [bucket.allow("d") for _ in range(4)] == [True, True, True, False]
    clock.t += 1.0  # 1 zapytanie na sekundę
    assert bucket.allow("d")
    assert bucket.allow("inne-urządzenie")


def test_lockout_after_failures_and_expiry():
    clock = Clock()
    lock = FailureLockout(max_failures=3, window_s=60, lockout_s=600, clock=clock)
    for _ in range(3):
        lock.record_failure("1.2.3.4")
    assert lock.is_blocked("1.2.3.4")
    assert not lock.is_blocked("5.6.7.8")
    clock.t += 601
    assert not lock.is_blocked("1.2.3.4")


def test_success_resets_failure_counter():
    lock = FailureLockout(max_failures=3)
    lock.record_failure("k")
    lock.record_failure("k")
    lock.record_success("k")
    lock.record_failure("k")
    assert not lock.is_blocked("k")


# --- walidacja ----------------------------------------------------------
PNG = "data:image/png;base64,iVBORw0KGgo="


def test_valid_text_and_image_message():
    out = clean_messages(
        [
            {"role": "user", "content": "hej", "name": "ignored", "extra": 1},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "co to?"},
                    {"type": "image_url", "image_url": {"url": PNG}},
                ],
            },
        ]
    )
    assert out[0] == {"role": "user", "content": "hej"}  # nieznane pola usunięte
    assert out[1]["content"][1]["image_url"]["url"] == PNG


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data",  # SSRF
        "file:///etc/passwd",
        "data:text/html;base64,PHNjcmlwdD4=",
        "data:image/png;base64,abc<script>",
    ],
)
def test_rejects_non_inline_or_malformed_images(url):
    with pytest.raises(ValidationError):
        clean_messages([{"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}}]}])


def test_rejects_too_many_images():
    parts = [{"type": "image_url", "image_url": {"url": PNG}}] * (MAX_IMAGES + 1)
    with pytest.raises(ValidationError):
        clean_messages([{"role": "user", "content": parts}])


@pytest.mark.parametrize(
    "messages",
    [
        [],
        "tekst",
        [{"role": "tool", "content": "x"}],
        [{"role": "user", "content": None}],
        [{"role": "user", "content": "x" * 100_001}],
        [{"role": "user", "content": [{"type": "audio", "data": "x"}]}],
    ],
)
def test_rejects_invalid_messages(messages):
    with pytest.raises(ValidationError):
        clean_messages(messages)


def test_params_are_clamped_and_unknown_dropped():
    params = clean_params(
        {"temperature": 9, "max_tokens": 10**9, "top_p": -1, "seed": 1, "options": {"num_gpu": 99}}
    )
    assert params == {"temperature": 2.0, "max_tokens": MAX_TOKENS_CAP, "top_p": 0.0}


@pytest.mark.parametrize("body", [{"temperature": "1"}, {"max_tokens": True}, {"stop": ["x"] * 10}])
def test_params_reject_bad_types(body):
    with pytest.raises(ValidationError):
        clean_params(body)
