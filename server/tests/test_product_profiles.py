"""Kontrola pliku profili produktów wdrożeniowych (bez sekretów)."""

from __future__ import annotations

import json
from pathlib import Path

from app.profiles import load_profiles

ROOT = Path(__file__).resolve().parents[2]
PRODUCTS_FILE = ROOT / "deploy" / "acer" / "app-profiles.products.json"
APPS = {
    "signalsend",
    "signalsend-demo",
    "osk",
    "serwispro",
    "eskarbonka",
    "epapug",
    "osiedle",
}


def test_products_file_has_all_apps_groq_only_and_no_secrets() -> None:
    raw_text = PRODUCTS_FILE.read_text(encoding="utf-8")
    profiles = load_profiles(str(PRODUCTS_FILE))

    assert set(profiles) == APPS
    for profile in profiles.values():
        assert profile.provider == "groq"
        assert profile.models
        assert profile.tokens_per_min > 0
        assert profile.daily_calls > 0
        assert profile.scopes == ("chat",)

    assert profiles["osk"].data_class == "demo"
    assert profiles["signalsend-demo"].data_class == "demo"
    for key in APPS - {"osk", "signalsend-demo"}:
        assert profiles[key].data_class == "production"

    for marker in ("gsk_", "nvapi-", "vs_", "sk-"):
        assert marker not in raw_text


def test_products_limits_fit_groq_free_tier() -> None:
    profiles = load_profiles(str(PRODUCTS_FILE))

    assert sum(profile.rate_per_min for profile in profiles.values()) <= 30
    assert sum(profile.tokens_per_min for profile in profiles.values()) <= 8_000
    assert sum(profile.daily_calls for profile in profiles.values()) <= 1_000


def test_products_file_is_plain_json_without_env_or_comments() -> None:
    data = json.loads(PRODUCTS_FILE.read_text(encoding="utf-8"))
    assert set(data) == {"apps"}
    assert "${" not in PRODUCTS_FILE.read_text(encoding="utf-8")
