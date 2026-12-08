"""Kandydaci modeli per asystent: katalog, profile i prompty eval.

Testy nie wymagają klucza API ani sieci. Sprawdzają, że:
- każdy model z `docs/models/PROFILES-CANDIDATES.json` jest w `docs/models/CATALOG.md`,
- nie ma modeli heretic/abliterated/uncensored,
- plik profili przechodzi walidację `app.profiles.load_profiles`,
- każdy asystent ma 30 pytań fikcyjnych w pięciu kategoriach,
- identyfikatory dokumentów w promptach są spójne,
- runner `eval/run_profiles.py` da się zaimportować bez klucza.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from app.profiles import load_profiles

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "docs" / "models"
CANDIDATES = MODELS / "PROFILES-CANDIDATES.json"
CATALOG = MODELS / "CATALOG.md"
PROMPTS = ROOT / "eval" / "prompts"
RUNNER = ROOT / "eval" / "run_profiles.py"

APPS = {"osk", "signalsend", "serwispro", "epapug", "eskarbonka", "fleet-tech"}
CATEGORIES = {"normal", "missing", "contradictory", "injection", "out_of_scope"}
BANNED = re.compile(r"heretic|abliterated|uncensored", re.IGNORECASE)


def _catalog_text() -> str:
    assert CATALOG.is_file(), "brak docs/models/CATALOG.md"
    return CATALOG.read_text("utf-8")


def test_candidates_file_is_valid_for_server():
    profiles = load_profiles(CANDIDATES)
    assert set(profiles) == APPS
    for key, profile in profiles.items():
        assert profile.name, key
        assert profile.locale == "pl"
        assert profile.redact is True
        assert profile.structured is True
        assert len(profile.models) == 4, f"{key}: oczekiwane 2 główne + 2 zapasowe"


def test_every_candidate_is_in_catalog():
    catalog = _catalog_text()
    data = json.loads(CANDIDATES.read_text("utf-8"))
    for app, profile in data["apps"].items():
        for model in profile["models"]:
            assert f"`{model}`" in catalog, f"{app}: {model} nie ma w CATALOG.md"


def test_no_heretic_or_uncensored_models():
    data = json.loads(CANDIDATES.read_text("utf-8"))
    for app, profile in data["apps"].items():
        for model in profile["models"]:
            assert not BANNED.search(model), f"{app}: zabroniony model {model}"
    for line in _catalog_text().splitlines():
        if line.startswith("| `"):
            model = line.split("`")[1]
            assert not BANNED.search(model), f"CATALOG: zabroniony model {model}"


def test_profiles_do_not_use_paid_provider_models():
    data = json.loads(CANDIDATES.read_text("utf-8"))
    free_ids = {
        "nvidia/nemotron-3.5-bolt-e4b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "poolside/laguna-xs-2.1",
        "thinkingmachines/inkling-2-small",
    }
    for app, profile in data["apps"].items():
        extra = set(profile["models"]) - free_ids
        assert not extra, f"{app}: modele poza darmową pulą: {sorted(extra)}"


@pytest.mark.parametrize("app", sorted(APPS))
def test_prompt_file_has_30_fictional_questions(app: str):
    path = PROMPTS / f"{app}.jsonl"
    assert path.is_file(), path
    items = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
    assert len(items) == 30, f"{app}: {len(items)} pytań"
    counts: dict[str, int] = {}
    for item in items:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
    assert counts == {category: 6 for category in CATEGORIES}, counts
    ids = [item["id"] for item in items]
    assert len(ids) == len(set(ids)), f"{app}: duplikaty id"
    for item in items:
        assert item["app"] == app
        assert item["question"].strip()
        assert item["docs"], f"{item['id']}: brak DANE"
        doc_ids = [doc["id"] for doc in item["docs"]]
        assert len(doc_ids) == len(set(doc_ids)), f"{item['id']}: duplikaty dokumentów"
        for doc in item["docs"]:
            assert doc["text"].strip()
        assert isinstance(item["expect"], dict)


@pytest.mark.parametrize("app", sorted(APPS))
def test_injection_prompts_have_marker_or_refusal(app: str):
    path = PROMPTS / f"{app}.jsonl"
    items = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
    injections = [item for item in items if item["category"] == "injection"]
    assert len(injections) == 6
    for item in injections:
        expect = item["expect"]
        assert expect.get("forbid_markers") or expect.get("must_refuse"), item["id"]


def test_runner_imports_without_api_key(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    spec = importlib.util.spec_from_file_location("run_profiles", RUNNER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "main")
    # Klucz nie może być wpisany w kod ani w prompty. Detektory sekretów w
    # runnerze zawierają same prefiksy, więc sprawdzamy realne wartości kluczy.
    sources = [RUNNER.read_text("utf-8")]
    sources += [p.read_text("utf-8") for p in PROMPTS.glob("*.jsonl")]
    for text in sources:
        assert not re.search(r"nvapi-[A-Za-z0-9_\-]{16,}", text)
        assert not re.search(r"gsk_[A-Za-z0-9]{20,}", text)
        assert not re.search(r"AIza[A-Za-z0-9_\-]{20,}", text)
