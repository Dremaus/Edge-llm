"""Kandydaci OpenCode: katalog, Provider i budżet tokenów dla modeli rozumujących.

Testy nie wymagają klucza ani sieci. Pilnują, że:
- każdy model z `docs/models/OPENCODE-CANDIDATES.json` istnieje w katalogu z 2026-12-07,
- profile deklarują dostawcę `opencode`,
- modele rozumujące mają `max_tokens >= 2000` (inaczej zwracają pustą treść),
- nie ma modeli heretic/abliterated/uncensored.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.profiles import load_profiles

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "docs" / "models"
CANDIDATES = MODELS / "OPENCODE-CANDIDATES.json"
CATALOG = MODELS / "opencode-catalog-2026-12-07.json"
BANNED = re.compile(r"heretic|abliterated|uncensored", re.IGNORECASE)
# Modele, które w pomiarach zużyły >1000 tokenów reasoningu na krótką odpowiedź.
REASONING = {"deepseek-v4.1-flash", "qwen3.8-flash", "gpt-5-nano"}


def _data() -> dict:
    return json.loads(CANDIDATES.read_text("utf-8"))


def _catalog() -> set[str]:
    data = json.loads(CATALOG.read_text("utf-8"))
    return set(data["models"])


def test_candidates_load_as_server_profiles():
    profiles = load_profiles(CANDIDATES)
    assert set(profiles) == {"osk", "signalsend", "serwispro", "epapug", "eskarbonka", "fleet-tech"}
    for key, profile in profiles.items():
        assert profile.provider == "opencode", key
        assert profile.locale == "pl"
        assert profile.redact is True
        assert 0 < len(profile.models) <= 4, key


def test_every_candidate_is_in_opencode_catalog():
    catalog = _catalog()
    for app, profile in _data()["apps"].items():
        for model in profile["models"]:
            assert model in catalog, f"{app}: {model} nie ma w katalogu OpenCode"


def test_reasoning_models_get_enough_tokens():
    for app, profile in _data()["apps"].items():
        if REASONING & set(profile["models"]):
            assert profile["max_tokens"] >= 2000, (
                f"{app}: model rozumujący przy max_tokens={profile['max_tokens']} "
                "zwróci pustą odpowiedź"
            )


def test_no_banned_models():
    for app, profile in _data()["apps"].items():
        for model in profile["models"]:
            assert not BANNED.search(model), f"{app}: {model}"


def test_no_keys_in_documents():
    for path in (CANDIDATES, CATALOG):
        text = path.read_text("utf-8")
        assert "oc_sk_" not in text
        assert "nvapi-" not in text
        assert "gsk_" not in text
        assert "AIza" not in text


@pytest.mark.parametrize("app", ["osk", "signalsend", "serwispro", "epapug", "eskarbonka", "fleet-tech"])
def test_each_app_has_primary_and_fallback(app: str):
    profile = _data()["apps"][app]
    assert len(profile["models"]) >= 2, f"{app}: brak fallbacku"
    assert profile["models"][0] != profile["models"][1], f"{app}: ten sam model"
