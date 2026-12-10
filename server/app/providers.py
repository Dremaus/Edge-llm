"""Wybór dostawcy modelu na podstawie profilu aplikacji.

Każdy profil deklaruje jednego dostawcę (`provider`). Router pilnuje, żeby model
z profilu trafił do właściwego klienta, i odmawia startu, gdy ten sam identyfikator
modelu jest przypisany do dwóch różnych dostawców.

Dostawcy są zgodni z OpenAI, więc korzystają z tego samego klienta HTTP; różnią się
adresem, kluczem i etykietą w komunikatach błędów. Klucze czytamy wyłącznie ze
środowiska.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

from .config import Settings
from .llm import LLMClient, OllamaClient
from .nvidia import NvidiaClient, NvidiaError
from .profiles import PROVIDERS, AppProfile, ProfileError, ProfileStore

__all__ = [
    "PROVIDERS",
    "ProviderRouter",
    "build_provider_clients",
    "chat_model_providers",
    "model_providers",
    "profile_model_provider",
]


def build_provider_clients(settings: Settings) -> dict[str, LLMClient]:
    """Tworzy klientów tylko dla dostawców, którzy mają klucz w środowisku."""
    clients: dict[str, LLMClient] = {}
    # Klient NVIDIA powstaje zawsze (tak jak dotychczas); brak klucza daje czytelny 503.
    clients["nvidia"] = NvidiaClient(
        settings.nvidia_base_url,
        settings.nvidia_api_key,
        settings.request_timeout_s,
        provider_label="NVIDIA",
    )
    if settings.groq_api_key:
        clients["groq"] = NvidiaClient(
            settings.groq_base_url,
            settings.groq_api_key,
            settings.request_timeout_s,
            provider_label="Groq",
        )
    if settings.google_api_key:
        clients["google"] = NvidiaClient(
            settings.google_base_url,
            settings.google_api_key,
            settings.request_timeout_s,
            provider_label="Google",
        )
    if settings.opencode_api_key:
        clients["opencode"] = NvidiaClient(
            settings.opencode_endpoint,
            settings.opencode_api_key,
            settings.request_timeout_s,
            provider_label="OpenCode",
            # Go wymaga stabilnego identyfikatora sesji; dla płatnych modeli jest opcjonalny.
            extra_headers={"x-opencode-session": f"ses_versus_{uuid.uuid4().hex[:12]}"},
        )
    # Ollama jest zawsze lokalna (127.0.0.1) i nie wymaga klucza. Dzięki temu profil
    # budki może działać nawet gdy serwer domyślnie używa dostawcy chmurowego.
    clients["ollama"] = OllamaClient(settings.ollama_url, settings.request_timeout_s)
    return clients


def model_providers(profiles: dict[str, AppProfile]) -> dict[str, str]:
    """Mapa model → dostawca. Konflikt oznacza błąd konfiguracji, nie ciche nadpisanie."""
    mapping: dict[str, str] = {}
    for profile in profiles.values():
        # Profile booth/web mają własny wybór dostawcy (nim/local) i nie korzystają
        # z routera czatu; nie mogą powodować konfliktu modeli dla czatu.
        if profile.booth or profile.web:
            continue
        for model in profile.models:
            provider = profile.providers.get(model, profile.provider)
            previous = mapping.get(model)
            if previous is not None and previous != provider:
                raise ProfileError(
                    f"Model {model!r} jest przypisany do dwóch dostawców: "
                    f"{previous} i {provider} (profil {profile.key})"
                )
            mapping[model] = provider
    return mapping


def profile_model_provider(profiles: ProfileStore, model: str) -> str | None:
    """Dostawca modelu z aktualnych profili; konflikt kończy się błędem 503.

    Profile są przeładowywane bez restartu serwera, więc router nie może
    opierać się wyłącznie na mapie z chwili startu. Nowy model z profilem
    produkcyjnym musi trafić do Groq, a nie do domyślnego klienta NVIDIA.
    """
    found: set[str] = set()
    for profile in profiles.all().values():
        if profile.booth or profile.web:
            continue
        if model in profile.models:
            found.add(profile.providers.get(model, profile.provider))
    if len(found) > 1:
        raise NvidiaError(
            f"Model {model!r} jest przypisany do wielu dostawców: {sorted(found)}",
            503,
            False,
        )
    return next(iter(found), None)


def chat_model_providers(
    settings: Settings, profiles: dict[str, AppProfile]
) -> dict[str, str]:
    """Mapa model -> provider dla czatu, z opcjonalnym top-level Groq.

    Groq R1 nie jest profilem aplikacji; to model wybierany w głównym czacie.
    Flaga i klucz muszą być aktywne, inaczej model nie istnieje dla routera ani
    dla listy modeli.
    """
    mapping = model_providers(profiles)
    if not settings.groq_reasoning_available:
        return mapping
    model = settings.groq_reasoning_model.strip()
    previous = mapping.get(model)
    if previous is not None and previous != "groq":
        raise ProfileError(
            f"Model {model!r} jest przypisany do dwóch dostawców: "
            f"{previous} i groq (model Groq)"
        )
    mapping[model] = "groq"
    return mapping


class ProviderRouter:
    """Klient LLM, który kieruje model do dostawcy zadeklarowanego w profilu."""

    def __init__(
        self,
        default: LLMClient,
        clients: dict[str, LLMClient],
        providers: dict[str, str],
        provider_resolver: Callable[[str], str | None] | None = None,
    ) -> None:
        self._default = default
        self._clients = clients
        self._providers = providers
        # Profile mogą się przeładować bez restartu serwera. Resolver czyta
        # aktualną mapę model -> dostawca, więc nowy profil nie spadnie na
        # domyślnego klienta (dla produkcji: NVIDIA trial).
        self._provider_resolver = provider_resolver

    def provider_for(self, model: str) -> str:
        if self._provider_resolver is not None:
            dynamic = self._provider_resolver(model)
            if dynamic:
                return dynamic
        return self._providers.get(model, "")

    def _pick(self, model: str) -> LLMClient:
        provider = self.provider_for(model) or None
        if provider is None:
            return self._default
        client = self._clients.get(provider)
        if client is None:
            raise NvidiaError(
                f"Dostawca {provider} nie ma klucza na serwerze", 503, False
            )
        return client

    async def complete(self, model: str, messages: list[dict[str, Any]], **params: Any) -> str:
        return await self._pick(model).complete(model, messages, **params)

    async def complete_usage(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> tuple[str, dict[str, Any]]:
        client = self._pick(model)
        usage_method = getattr(client, "complete_usage", None)
        if usage_method is None:
            return await client.complete(model, messages, **params), {}
        return await usage_method(model, messages, **params)

    async def complete_message(
        self, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        client = self._pick(model)
        message_method = getattr(client, "complete_message", None)
        if message_method is None:
            raise NvidiaError("Wybrany dostawca nie obsługuje narzędzi", 400, False)
        return await message_method(model, messages, tools)

    def stream(
        self, model: str, messages: list[dict[str, Any]], **params: Any
    ) -> AsyncIterator[bytes]:
        return self._pick(model).stream(model, messages, **params)

    async def list_models(self) -> list[str]:
        return await self._default.list_models()
