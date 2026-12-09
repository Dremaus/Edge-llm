from __future__ import annotations

import os
import stat
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.security.pairing import CODE_TTL_S, MAX_BAD_ATTEMPTS, PairingError, PairingManager
from app.security.tokens import TokenStore


class Clock:
    def __init__(self) -> None:
        self.t = 1_000_000.0

    def __call__(self) -> float:
        return self.t


def make(tmp_path=None):
    clock = Clock()
    tokens = TokenStore()
    path = tmp_path / "pairing.json" if tmp_path else None
    return PairingManager(tokens, path, clock=clock), tokens, clock


def test_code_exchanged_for_working_token():
    mgr, tokens, _ = make()
    code, _ = mgr.new_code()
    device_id, token, scopes = mgr.redeem(code, "Telefon Witka")
    assert scopes == []
    assert tokens.verify(token).id == device_id
    assert tokens.verify(token).name == "Telefon Witka"


def test_code_is_single_use():
    mgr, *_ = make()
    code, _ = mgr.new_code()
    mgr.redeem(code, "a")
    with pytest.raises(PairingError):
        mgr.redeem(code, "b")


def test_code_expires():
    mgr, _, clock = make()
    code, _ = mgr.new_code()
    clock.t += CODE_TTL_S + 1
    with pytest.raises(PairingError):
        mgr.redeem(code, "a")


def test_ttl_from_env_is_clamped(monkeypatch):
    monkeypatch.setenv("EDGE_PAIRING_TTL_S", "43200")
    mgr, _, clock = make()
    _, expires = mgr.new_code()
    assert expires - clock.t == 43200
    monkeypatch.setenv("EDGE_PAIRING_TTL_S", "5")
    mgr, _, clock = make()
    _, expires = mgr.new_code()
    assert expires - clock.t == 60


def test_cli_batch_creates_unique_codes(tmp_path, monkeypatch, capsys):
    from app.security.pairing import _cli

    monkeypatch.setenv("EDGE_TOKENS_FILE", str(tmp_path / "tokens.json"))
    monkeypatch.setenv("EDGE_PAIRING_FILE", str(tmp_path / "pairing.json"))
    assert _cli(["new", "3"]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if "ważny do" in line]
    codes = [line.split()[1] for line in lines]
    assert len(codes) == 3 and len(set(codes)) == 3
    assert _cli(["new", "0"]) == 2


def test_code_accepts_formatting_variants():
    mgr, *_ = make()
    code, _ = mgr.new_code()
    assert mgr.redeem(code.lower().replace("-", " "), "a")


def test_too_many_bad_attempts_burns_codes():
    mgr, *_ = make()
    code, _ = mgr.new_code()
    for _ in range(MAX_BAD_ATTEMPTS):
        with pytest.raises(PairingError):
            mgr.redeem("AAAA-AAAA-AA", "atak")
    with pytest.raises(PairingError):
        mgr.redeem(code, "spóźniony")


def test_only_hash_on_disk_with_strict_permissions(tmp_path):
    mgr, *_ = make(tmp_path)
    code, _ = mgr.new_code()
    path = tmp_path / "pairing.json"
    assert code.replace("-", "") not in path.read_text()
    if os.name == "posix":
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_code_created_by_cli_process_is_redeemable_by_server(tmp_path):
    path = tmp_path / "pairing.json"
    tokens_path = tmp_path / "tokens.json"
    cli = PairingManager(TokenStore(tokens_path), path)
    code, _ = cli.new_code()
    server = PairingManager(TokenStore(tokens_path), path)
    _, token, _ = server.redeem(code, "Telefon")
    assert token.startswith("vs_")


@pytest.mark.parametrize("bad", ["", "123", "X" * 50, None])
def test_malformed_codes_rejected(bad):
    mgr, *_ = make()
    mgr.new_code()
    with pytest.raises(PairingError):
        mgr.redeem(bad, "a")


def test_cli_rejects_bad_arguments(tmp_path, monkeypatch):
    from app.security.pairing import _cli

    monkeypatch.setenv("EDGE_TOKENS_FILE", str(tmp_path / "tokens.json"))
    monkeypatch.setenv("EDGE_PAIRING_FILE", str(tmp_path / "pairing.json"))
    assert _cli([]) == 2
    assert _cli(["new", "abc"]) == 2
    assert _cli(["new", "51"]) == 2


def test_code_expires_at_exact_boundary():
    mgr, _, clock = make()
    code, _ = mgr.new_code()
    clock.t += CODE_TTL_S
    with pytest.raises(PairingError):
        mgr.redeem(code, "a")


def test_redeem_uses_scopes_of_matching_code_not_last():
    mgr, tokens, _ = make()
    owner_code, _ = mgr.new_code(scopes=["repos"])
    mgr.new_code()  # kod bez zakresów, dodany później
    _, token, scopes = mgr.redeem(owner_code, "Telefon właściciela")
    record = tokens.verify(token)
    assert record is not None
    assert record.scopes == ["repos"]
    assert scopes == ["repos"]


def test_parallel_redeem_of_one_code_succeeds_once():
    mgr, tokens, _ = make()
    code, _ = mgr.new_code()

    def attempt(index: int):
        try:
            return mgr.redeem(code, f"Telefon {index}")
        except PairingError:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(8)))

    winners = [result for result in results if result is not None]
    assert len(winners) == 1
    assert tokens.verify(winners[0][1]) is not None
