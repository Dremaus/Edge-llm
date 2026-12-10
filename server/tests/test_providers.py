from __future__ import annotations

import json
import os

import httpx
import pytest

from app.config import Settings
from app.nvidia import NvidiaClient, NvidiaError
from app.profiles import AppProfile, ProfileError, ProfileStore, load_profiles
from app.providers import (
    ProviderRouter,
    build_provider_clients,
    model_providers,
    profile_model_provider,
)


def profile(key: str, provider: str, models: tuple[str, ...]) -> AppProfile:
    return AppProfile(key=key, name=key, system="test", models=models, provider=provider)


def settings(**kwargs) -> Settings:
    base = {
        "nvidia_api_key": "",
        "groq_api_key": "",
        "google_api_key": "",
        "opencode_api_key": "",
        "opencode_go": False,
    }
    base.update(kwargs)
    return Settings(**base)


def test_nvidia_client_exists_even_without_key():
    clients = build_provider_clients(settings())
    assert "nvidia" in clients
    assert "groq" not in clients
    assert "google" not in clients
    assert "opencode" not in clients
    # Ollama jest zawsze dostępna lokalnie (bez klucza) i nie jest chmurowa.
    assert "ollama" in clients


def test_ollama_client_points_at_local_url():
    clients = build_provider_clients(settings(ollama_url="http://127.0.0.1:11434/v1"))
    assert clients["ollama"]._base_url == "http://127.0.0.1:11434/v1"


def test_extra_providers_need_their_own_key():
    clients = build_provider_clients(
        settings(nvidia_api_key="dummy-nvidia", groq_api_key="dummy-groq", google_api_key="dummy-google")
    )
    assert {"nvidia", "groq", "google"} <= set(clients)
    assert "opencode" not in clients


def test_opencode_base_url_depends_on_plan():
    paid = build_provider_clients(settings(nvidia_api_key="x", opencode_api_key="dummy-opencode"))
    assert paid["opencode"]._base_url == "https://opencode.ai/inference/openai/v1"

    go = build_provider_clients(
        settings(nvidia_api_key="x", opencode_api_key="dummy-opencode", opencode_go=True)
    )
    assert go["opencode"]._base_url == "https://opencode.ai/inference/go/openai/v1"


def test_go_client_sends_session_header():
    clients = build_provider_clients(
        settings(nvidia_api_key="x", opencode_api_key="dummy-opencode", opencode_go=True)
    )
    headers = clients["opencode"]._headers()
    assert headers["x-opencode-session"].startswith("ses_versus_")


def test_model_providers_rejects_conflict():
    profiles = {
        "a": profile("a", "groq", ("qwen3.8-flash",)),
        "b": profile("b", "google", ("qwen3.8-flash",)),
    }
    with pytest.raises(ProfileError):
        model_providers(profiles)


def test_profile_accepts_known_provider(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        '{"apps": {"osk": {"name": "OSK", "system": "test", "models": ["glm-5.3-flash"], '
        '"provider": "opencode"}}}',
        encoding="utf-8",
    )
    parsed = load_profiles(path)
    assert parsed["osk"].provider == "opencode"


def test_profile_defaults_to_nvidia_and_rejects_unknown_provider(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        '{"apps": {"osk": {"name": "OSK", "system": "test", "models": ["m"]}}}',
        encoding="utf-8",
    )
    assert load_profiles(path)["osk"].provider == "nvidia"

    path.write_text(
        '{"apps": {"osk": {"name": "OSK", "system": "test", "models": ["m"], '
        '"provider": "openrouter"}}}',
        encoding="utf-8",
    )
    with pytest.raises(ProfileError):
        load_profiles(path)


def test_model_providers_maps_each_model():
    profiles = {
        "a": profile("a", "groq", ("qwen3.8-flash", "gpt-oss-120b")),
        "b": profile("b", "google", ("gemini-3.5-flash-lite",)),
    }
    mapping = model_providers(profiles)
    assert mapping["qwen3.8-flash"] == "groq"
    assert mapping["gemini-3.5-flash-lite"] == "google"


def test_mixed_profile_overrides_single_model_provider():
    mixed = AppProfile(
        key="signalsend",
        name="SignalSend",
        system="test",
        models=("nvidia/nemotron-3.5-bolt-e4b", "deepseek-v4.1-flash"),
        provider="nvidia",
        providers={"deepseek-v4.1-flash": "opencode"},
    )
    mapping = model_providers({"signalsend": mixed})
    assert mapping["nvidia/nemotron-3.5-bolt-e4b"] == "nvidia"
    assert mapping["deepseek-v4.1-flash"] == "opencode"


def test_profile_rejects_override_for_unknown_model(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        '{"apps": {"osk": {"name": "OSK", "system": "test", "models": ["m"], '
        '"providers": {"inny": "opencode"}}}}',
        encoding="utf-8",
    )
    with pytest.raises(ProfileError):
        load_profiles(path)


def test_profile_rejects_unknown_override_provider(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        '{"apps": {"osk": {"name": "OSK", "system": "test", "models": ["m"], '
        '"providers": {"m": "openrouter"}}}}',
        encoding="utf-8",
    )
    with pytest.raises(ProfileError):
        load_profiles(path)


def test_override_conflict_between_profiles_is_rejected():
    a = AppProfile(
        key="a", name="a", system="test", models=("deepseek-v4.1-flash",), provider="nvidia",
        providers={"deepseek-v4.1-flash": "opencode"},
    )
    b = AppProfile(
        key="b", name="b", system="test", models=("deepseek-v4.1-flash",), provider="groq",
    )
    with pytest.raises(ProfileError):
        model_providers({"a": a, "b": b})


def test_profile_model_provider_sees_profile_added_after_start(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"apps": {}}), encoding="utf-8")
    store = ProfileStore(path)
    model = "qwen/qwen3.8-27b"
    assert profile_model_provider(store, model) is None

    path.write_text(
        json.dumps(
            {
                "apps": {
                    "osk": {
                        "name": "OSK",
                        "system": "test",
                        "models": [model],
                        "provider": "groq",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000_000))

    assert profile_model_provider(store, model) == "groq"


def test_profile_model_provider_refuses_conflicting_providers(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps(
            {
                "apps": {
                    "alpha": {
                        "name": "A",
                        "system": "test",
                        "models": ["shared"],
                        "provider": "nvidia",
                    },
                    "beta": {
                        "name": "B",
                        "system": "test",
                        "models": ["shared"],
                        "provider": "groq",
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(NvidiaError) as error:
        profile_model_provider(ProfileStore(path), "shared")
    assert error.value.status_code == 503


class FakeClient:
    def __init__(self, label: str) -> None:
        self.label = label
        self.calls: list[tuple[str, str]] = []

    async def complete(self, model: str, messages, **params) -> str:
        self.calls.append(("complete", model))
        return f"{self.label}:{model}"

    async def complete_usage(self, model: str, messages, **params):
        self.calls.append(("usage", model))
        return f"{self.label}:{model}", {"prompt_tokens": 1}

    def stream(self, model: str, messages, **params):
        self.calls.append(("stream", model))
        return iter([b"data: [DONE]\n\n"])

    async def list_models(self) -> list[str]:
        return [self.label]


@pytest.mark.asyncio
async def test_router_sends_model_to_its_provider():
    default = FakeClient("default")
    groq = FakeClient("groq")
    router = ProviderRouter(
        default,
        {"groq": groq},
        {"qwen3.8-flash": "groq"},
    )

    assert await router.complete("qwen3.8-flash", []) == "groq:qwen3.8-flash"
    assert await router.complete("main-model", []) == "default:main-model"
    assert groq.calls == [("complete", "qwen3.8-flash")]


@pytest.mark.asyncio
async def test_router_resolver_overrides_stale_mapping_and_avoids_fallback():
    default = FakeClient("default")
    groq = FakeClient("groq")
    router = ProviderRouter(
        default,
        {"groq": groq},
        {"qwen3.8-flash": "nvidia"},
        provider_resolver=lambda model: "groq" if model == "qwen3.8-flash" else None,
    )

    assert await router.complete("qwen3.8-flash", []) == "groq:qwen3.8-flash"
    assert default.calls == []
    assert await router.complete("main-model", []) == "default:main-model"


@pytest.mark.asyncio
async def test_router_complete_usage_passes_usage():
    default = FakeClient("default")
    groq = FakeClient("groq")
    router = ProviderRouter(default, {"groq": groq}, {"qwen3.8-flash": "groq"})
    text, usage = await router.complete_usage("qwen3.8-flash", [])
    assert text == "groq:qwen3.8-flash"
    assert usage == {"prompt_tokens": 1}


@pytest.mark.asyncio
async def test_router_fails_closed_when_provider_has_no_key():
    router = ProviderRouter(FakeClient("default"), {}, {"qwen3.8-flash": "groq"})
    with pytest.raises(NvidiaError) as error:
        await router.complete("qwen3.8-flash", [])
    assert error.value.status_code == 503
    assert "groq" in str(error.value)


@pytest.mark.asyncio
async def test_missing_key_message_names_provider():
    client = NvidiaClient("https://api.groq.com/openai/v1", "", provider_label="Groq")
    with pytest.raises(NvidiaError) as error:
        await client.complete("qwen3.8-flash", [])
    assert "Groq" in str(error.value)


@pytest.mark.asyncio
async def test_groq_client_uses_its_own_url_and_key():
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization", "")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
        )

    client = NvidiaClient(
        "https://api.groq.com/openai/v1",
        "dummy-groq",
        transport=httpx.MockTransport(handler),
        provider_label="Groq",
    )
    assert await client.complete("qwen3.8-flash", [{"role": "user", "content": "Hej"}]) == "ok"
    assert seen["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert seen["auth"] == "Bearer dummy-groq"


def test_profile_allow_identifiers_defaults_false_and_accepts_true(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        '{"apps": {"osk": {"name": "OSK", "system": "test", "models": ["m"]}}}',
        encoding="utf-8",
    )
    assert load_profiles(path)["osk"].allow_identifiers is False

    path.write_text(
        '{"apps": {"osk": {"name": "OSK", "system": "test", "models": ["m"], '
        '"allow_identifiers": true}}}',
        encoding="utf-8",
    )
    assert load_profiles(path)["osk"].allow_identifiers is True


def booth_profile(**overrides):
    base = {
        "name": "Budka",
        "models": ["bielik"],
        "provider": "local",
        "scopes": ["booth"],
        "booth": True,
    }
    base.update(overrides)
    return base


def test_booth_profile_requires_local_provider(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps({"apps": {"epapug-booth": booth_profile(provider="nvidia")}}),
        encoding="utf-8",
    )
    with pytest.raises(ProfileError):
        load_profiles(path)


def test_booth_profile_requires_booth_scope_only(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps({"apps": {"epapug-booth": booth_profile(scopes=["chat"])}}),
        encoding="utf-8",
    )
    with pytest.raises(ProfileError):
        load_profiles(path)
    path.write_text(
        json.dumps({"apps": {"epapug-booth": booth_profile()}}),
        encoding="utf-8",
    )
    assert load_profiles(path)["epapug-booth"].booth is True

def test_answer_profiles_do_not_create_chat_provider_conflict():
    booth = AppProfile(
        key="epapug-booth", name="b", system="", models=("shared-model",),
        provider="local", scopes=("booth",), booth=True, stt_provider="local",
    )
    web = AppProfile(
        key="epapug-web", name="w", system="", models=("shared-model",),
        provider="nim", scopes=("web",), web=True, stt_provider="nim",
    )
    assert model_providers({"epapug-booth": booth, "epapug-web": web}) == {}
