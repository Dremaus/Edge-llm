from __future__ import annotations

from pathlib import Path

from app.profiles import load_profiles

ROOT = Path(__file__).resolve().parents[2]


def test_three_example_profiles_validate_and_include_osiedle():
    profiles = load_profiles(ROOT / "deploy" / "acer" / "app-profiles.three.example.json")
    assert {"signalsend", "osk", "serwispro", "osiedle"} <= set(profiles)
    osiedle = profiles["osiedle"]
    assert osiedle.name == "Osiedle Admin"
    assert osiedle.scopes == ("chat",)
    assert osiedle.structured is True
    assert osiedle.redact is True
    assert osiedle.allow_identifiers is False
    assert osiedle.notice.startswith("Szkic AI")
    assert osiedle.notice
