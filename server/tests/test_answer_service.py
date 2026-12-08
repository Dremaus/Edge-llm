"""Przełączanie NIM <-> lokalny mini PC jest zmianą konfiguracji profilu."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.answer_service import build_answerer, build_transcriber
from app.booth import ExtractiveAnswerer, LLMAnswerer
from app.config import Settings
from app.llm import OllamaClient
from app.nvidia import NvidiaClient
from app.profiles import ProfileError, load_profiles
from app.stt import OpenAITranscriber, WhisperClient


def parse(tmp_path: Path, **overrides):
    profile = {
        "name": "ePapug",
        "models": ["model-x"],
        "provider": "nim",
        "scopes": ["booth"],
        "booth": True,
    }
    profile.update(overrides)
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"apps": {"epapug-booth": profile}}), encoding="utf-8")
    return load_profiles(path)["epapug-booth"]


def settings(**overrides) -> Settings:
    base = {
        "provider": "ollama",
        "main_model": "m",
        "router_model": "m",
        "nvidia_api_key": "dummy-nvidia",
        "booth_answer_mode": "llm",
    }
    base.update(overrides)
    return Settings(**base)


def test_default_provider_for_answer_profile_is_nim(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps(
            {
                "apps": {
                    "epapug-web": {
                        "name": "web",
                        "models": ["model-x"],
                        "scopes": ["web"],
                        "web": True,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    profile = load_profiles(path)["epapug-web"]
    assert profile.provider == "nim"
    assert profile.stt_provider == "nim"


def test_nim_provider_builds_nvidia_and_audio_clients(tmp_path):
    profile = parse(
        tmp_path,
        endpoint="https://nim.example/v1",
        stt_endpoint="https://nim.example/v1/audio/transcriptions",
    )
    answerer = build_answerer(profile, settings())
    transcriber = build_transcriber(profile, settings())
    assert isinstance(answerer, LLMAnswerer)
    assert isinstance(answerer.llm, NvidiaClient)
    assert answerer.llm._base_url == "https://nim.example/v1"
    assert isinstance(transcriber, OpenAITranscriber)
    assert transcriber._url == "https://nim.example/v1/audio/transcriptions"


def test_local_provider_builds_ollama_and_whisper_clients(tmp_path):
    profile = parse(
        tmp_path,
        provider="local",
        stt_provider="local",
        endpoint="http://127.0.0.1:11434/v1",
        stt_endpoint="http://127.0.0.1:8081",
    )
    answerer = build_answerer(profile, settings())
    transcriber = build_transcriber(profile, settings())
    assert isinstance(answerer, LLMAnswerer)
    assert isinstance(answerer.llm, OllamaClient)
    assert answerer.llm._base_url == "http://127.0.0.1:11434/v1"
    assert isinstance(transcriber, WhisperClient)
    assert transcriber._url == "http://127.0.0.1:8081/inference"


def test_mixed_nim_model_and_local_stt_is_allowed(tmp_path):
    profile = parse(tmp_path, provider="nim", stt_provider="local")
    assert isinstance(build_transcriber(profile, settings()), WhisperClient)
    assert isinstance(build_answerer(profile, settings()).llm, NvidiaClient)


def test_extractive_mode_does_not_build_cloud_client(tmp_path):
    profile = parse(tmp_path)
    answerer = build_answerer(profile, settings(booth_answer_mode="extractive"))
    assert isinstance(answerer, ExtractiveAnswerer)


def test_invalid_provider_or_endpoint_is_rejected(tmp_path):
    with pytest.raises(ProfileError):
        parse(tmp_path, provider="nvidia")
    with pytest.raises(ProfileError):
        parse(tmp_path, endpoint="ftp://example")
    with pytest.raises(ProfileError):
        parse(tmp_path, stt_provider="cloud")
