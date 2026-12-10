"""Profile aplikacji korzystających z Versus przez token usługowy.

Profil jest wybierany przez token (`DeviceToken.app`), nigdy przez klienta HTTP.
Dzięki temu aplikacja nie może podmienić promptu systemowego, modeli ani limitów.

Plik JSON (ścieżka `EDGE_APP_PROFILES_FILE`):

```json
{
  "apps": {
    "signalsend": {
      "name": "SignalSend",
      "system": "Jesteś redaktorem B2B...",
      "models": ["nvidia/nemotron-3.5-bolt-e4b"],
      "max_tokens": 800,
      "temperature": 0.3,
      "rate_per_min": 20,
      "daily_tokens": 200000,
      "scopes": ["chat"],
      "structured": true,
      "redact": true,
      "locale": "pl"
    }
  }
}
```

Brak pliku oznacza brak profili: token usługowy dostaje 403 (fail closed).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROFILE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")
SCOPES = frozenset({"chat", "extract", "stt", "booth", "web"})
# "ollama" = model lokalny na urzadzeniu; profile budki nie moga wskazac chmury.
PROVIDERS = ("nvidia", "groq", "google", "opencode", "ollama")

MAX_SYSTEM_CHARS = 8000
MAX_MODEL_ID_CHARS = 120
DEFAULT_MAX_TOKENS = 800
DEFAULT_TEMPERATURE = 0.2
DEFAULT_RATE_PER_MIN = 20.0
DEFAULT_DAILY_TOKENS = 100_000


class ProfileError(ValueError):
    """Nieprawidłowa konfiguracja profili — serwer nie startuje z błędem."""


@dataclass(frozen=True)
class AppProfile:
    key: str
    name: str
    system: str
    models: tuple[str, ...]
    provider: str = "nvidia"
    # Nadpisania dostawcy dla pojedynczych modeli: {"deepseek-v4.1-flash": "opencode"}.
    # Pozwalają łączyć model NVIDIA z modelem z innego dostawcy w jednym profilu.
    providers: dict[str, str] = field(default_factory=dict)
    max_tokens: int = DEFAULT_MAX_TOKENS
    temperature: float = DEFAULT_TEMPERATURE
    rate_per_min: float = DEFAULT_RATE_PER_MIN
    # Tokeny na minutę (0 = bez limitu). Suma profili musi mieścić się w TPM dostawcy.
    tokens_per_min: int = 0
    daily_tokens: int = DEFAULT_DAILY_TOKENS
    # "production" = dane klientów; wolno tylko Groq, bez NVIDIA trial.
    data_class: str = "demo"
    scopes: tuple[str, ...] = ("chat",)
    structured: bool = False
    redact: bool = True
    # Czy profil może zwrócić VIN/token, o który użytkownik wprost poprosił.
    # Domyślnie False = blokada. Kanarki INJECTED-* są blokowane zawsze.
    allow_identifiers: bool = False
    # Tryb budki ZK/AS: odpowiedz z korpusu, STT + model wg konfiguracji profilu.
    booth: bool = False
    # Tryb strony ePapug: anonimowy endpoint publiczny, ten sam rdzen odpowiedzi.
    web: bool = False
    # Dla booth/web: "nim" (chmura NVIDIA, domyslnie) albo "local" (Ollama/whisper).
    # endpoint/stt_endpoint sa opcjonalne; brak = adres z EDGE_NVIDIA_BASE_URL /
    # EDGE_OLLAMA_URL / EDGE_WHISPER_URL. Przelaczenie to tylko zmiana JSON.
    endpoint: str = ""
    stt_provider: str = ""
    stt_endpoint: str = ""
    stt_model: str = ""
    booth_limit: int = 5
    booth_min_score: float = 3.0
    # Dzienny limit wywolan (0 = bez limitu); uzupelnia limit zapytan/min.
    daily_calls: int = 0
    locale: str = "pl"
    notice: str = ""


def _text(value: Any, field: str, *, required: bool = True, limit: int = MAX_SYSTEM_CHARS) -> str:
    if value is None:
        if required:
            raise ProfileError(f"Profil: brak pola {field}")
        return ""
    if not isinstance(value, str):
        raise ProfileError(f"Profil: {field} musi być tekstem")
    clean = value.strip()
    if required and not clean:
        raise ProfileError(f"Profil: {field} nie może być pusty")
    if len(clean) > limit:
        raise ProfileError(f"Profil: {field} dłuższe niż {limit} znaków")
    return clean


def _int(value: Any, field: str, default: int, low: int, high: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise ProfileError(f"Profil: {field} musi być liczbą całkowitą")
    if not low <= value <= high:
        raise ProfileError(f"Profil: {field} musi być w zakresie {low}–{high}")
    return value


def _float(value: Any, field: str, default: float, low: float, high: float) -> float:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProfileError(f"Profil: {field} musi być liczbą")
    number = float(value)
    if not low <= number <= high:
        raise ProfileError(f"Profil: {field} musi być w zakresie {low}–{high}")
    return number


def _bool(value: Any, field: str, default: bool) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ProfileError(f"Profil: {field} musi być true/false")
    return value


def _parse_profile(key: str, raw: Any) -> AppProfile:
    if not PROFILE_KEY_RE.fullmatch(key):
        raise ProfileError(f"Profil: nieprawidłowy klucz {key!r}")
    if not isinstance(raw, dict):
        raise ProfileError(f"Profil {key}: musi być obiektem")
    allowed = {
        "name",
        "system",
        "models",
        "provider",
        "providers",
        "max_tokens",
        "temperature",
        "rate_per_min",
        "tokens_per_min",
        "daily_tokens",
        "scopes",
        "structured",
        "allow_identifiers",
        "booth",
        "web",
        "endpoint",
        "stt_provider",
        "stt_endpoint",
        "stt_model",
        "booth_limit",
        "booth_min_score",
        "daily_calls",
        "redact",
        "locale",
        "notice",
        "data_class",
    }
    unknown = set(raw) - allowed
    if unknown:
        raise ProfileError(f"Profil {key}: nieznane pola {sorted(unknown)}")

    models = raw.get("models")
    if not isinstance(models, list) or not models:
        raise ProfileError(f"Profil {key}: models musi być niepustą listą")
    clean_models: list[str] = []
    for model in models:
        if not isinstance(model, str) or not model.strip() or len(model) > MAX_MODEL_ID_CHARS:
            raise ProfileError(f"Profil {key}: nieprawidłowy identyfikator modelu")
        clean_models.append(model.strip())

    scopes_raw = raw.get("scopes", ["chat"])
    if not isinstance(scopes_raw, list) or not scopes_raw:
        raise ProfileError(f"Profil {key}: scopes musi być niepustą listą")
    bad_scopes = {s for s in scopes_raw if s not in SCOPES}
    if bad_scopes:
        raise ProfileError(f"Profil {key}: nieznane zakresy {sorted(bad_scopes)}")

    locale = raw.get("locale", "pl")
    if locale not in ("pl", "en"):
        raise ProfileError(f"Profil {key}: locale musi być 'pl' albo 'en'")

    answer_profile = bool(raw.get("booth") or raw.get("web"))
    provider = raw.get("provider", "nim" if answer_profile else "nvidia")
    if not isinstance(provider, str) or (
        provider not in PROVIDERS and provider not in ("nim", "local")
    ):
        raise ProfileError(
            f"Profil {key}: provider musi być jednym z {', '.join(PROVIDERS)} "
            f"albo nim/local dla booth/web"
        )

    overrides_raw = raw.get("providers", {})
    if overrides_raw is None:
        overrides_raw = {}
    if not isinstance(overrides_raw, dict):
        raise ProfileError(f"Profil {key}: providers musi być obiektem model→dostawca")
    overrides: dict[str, str] = {}
    for model_id, provider_id in overrides_raw.items():
        if model_id not in clean_models:
            raise ProfileError(
                f"Profil {key}: providers wskazuje model spoza listy models: {model_id}"
            )
        if provider_id not in PROVIDERS:
            raise ProfileError(
                f"Profil {key}: providers[{model_id}] musi być jednym z {', '.join(PROVIDERS)}"
            )
        overrides[model_id] = provider_id

    data_class = raw.get("data_class", "demo")
    if data_class not in ("demo", "production"):
        raise ProfileError(f"Profil {key}: data_class musi być 'demo' albo 'production'")
    if data_class == "production":
        if provider != "groq":
            raise ProfileError(
                f"Profil {key}: dane produkcyjne wymagają provider='groq' "
                "(NVIDIA trial jest zabroniony)"
            )
        non_groq = {model: p for model, p in overrides.items() if p != "groq"}
        if non_groq:
            raise ProfileError(
                f"Profil {key}: dane produkcyjne nie mogą kierować modeli poza groq: "
                f"{sorted(non_groq)}"
            )

    booth = _bool(raw.get("booth"), "booth", False)
    web = _bool(raw.get("web"), "web", False)
    scopes = tuple(sorted(set(scopes_raw)))
    stt_provider = _text(
        raw.get("stt_provider"), "stt_provider", required=False, limit=16
    )
    endpoint = _text(raw.get("endpoint"), "endpoint", required=False, limit=300)
    stt_endpoint = _text(
        raw.get("stt_endpoint"), "stt_endpoint", required=False, limit=300
    )
    stt_model = _text(raw.get("stt_model"), "stt_model", required=False, limit=120)
    if booth and web:
        raise ProfileError(f"Profil {key}: booth i web sa wzajemnie wykluczone")
    if not (booth or web):
        if provider in ("nim", "local"):
            raise ProfileError(f"Profil {key}: provider nim/local tylko dla booth/web")
        if stt_provider or endpoint or stt_endpoint or stt_model:
            raise ProfileError(
                f"Profil {key}: endpoint/stt_provider/stt_endpoint tylko dla booth/web"
            )
    if web:
        if provider not in ("nim", "local") or overrides:
            raise ProfileError(
                f"Profil {key}: tryb web wymaga provider=nim/local bez nadpisan dostawcow"
            )
        if set(scopes) != {"web"}:
            raise ProfileError(f"Profil {key}: tryb web wymaga scopes=['web']")
        if _bool(raw.get("structured"), "structured", False):
            raise ProfileError(f"Profil {key}: tryb web nie uzywa structured")
    elif "web" in scopes:
        raise ProfileError(f"Profil {key}: zakres web wymaga web=true")
    if booth:
        if provider not in ("nim", "local") or overrides:
            raise ProfileError(
                f"Profil {key}: tryb budki wymaga provider=nim/local bez nadpisan dostawcow"
            )
        if set(scopes) != {"booth"}:
            raise ProfileError(f"Profil {key}: tryb budki wymaga scopes=['booth']")
        if _bool(raw.get("structured"), "structured", False):
            raise ProfileError(f"Profil {key}: tryb budki nie uzywa structured")
    elif "booth" in scopes:
        raise ProfileError(f"Profil {key}: zakres booth wymaga booth=true")
    if booth or web:
        stt_provider = stt_provider or provider
        if stt_provider not in ("nim", "local"):
            raise ProfileError(
                f"Profil {key}: stt_provider musi być nim albo local"
            )
        for field_name, value in (("endpoint", endpoint), ("stt_endpoint", stt_endpoint)):
            if value and not value.startswith(("http://", "https://")):
                raise ProfileError(f"Profil {key}: {field_name} musi być adresem http(s)")

    return AppProfile(
        key=key,
        name=_text(raw.get("name"), "name", limit=80),
        system=_text(raw.get("system"), "system", required=not booth and not web),
        models=tuple(clean_models),
        provider=provider,
        providers=overrides,
        max_tokens=_int(raw.get("max_tokens"), "max_tokens", DEFAULT_MAX_TOKENS, 16, 4096),
        temperature=_float(raw.get("temperature"), "temperature", DEFAULT_TEMPERATURE, 0.0, 2.0),
        rate_per_min=_float(
            raw.get("rate_per_min"), "rate_per_min", DEFAULT_RATE_PER_MIN, 1.0, 600.0
        ),
        tokens_per_min=_int(
            raw.get("tokens_per_min"), "tokens_per_min", 0, 0, 1_000_000
        ),
        daily_tokens=_int(
            raw.get("daily_tokens"), "daily_tokens", DEFAULT_DAILY_TOKENS, 1_000, 10_000_000
        ),
        data_class=data_class,
        scopes=scopes,
        structured=_bool(raw.get("structured"), "structured", False),
        allow_identifiers=_bool(raw.get("allow_identifiers"), "allow_identifiers", False),
        booth=booth,
        web=web,
        endpoint=endpoint,
        stt_provider=stt_provider,
        stt_endpoint=stt_endpoint,
        stt_model=stt_model,
        booth_limit=_int(raw.get("booth_limit"), "booth_limit", 5, 1, 20),
        booth_min_score=_float(raw.get("booth_min_score"), "booth_min_score", 3.0, 0.0, 1000.0),
        daily_calls=_int(raw.get("daily_calls"), "daily_calls", 0, 0, 1_000_000),
        redact=_bool(raw.get("redact"), "redact", True),
        locale=locale,
        notice=_text(raw.get("notice"), "notice", required=False, limit=400),
    )


def load_profiles(path: str | os.PathLike[str] | None) -> dict[str, AppProfile]:
    """Wczytuje profile; brak pliku = brak profili (nie błąd)."""
    if not path:
        return {}
    file = Path(path)
    if not file.exists():
        return {}
    try:
        data = json.loads(file.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise ProfileError(f"Nie można wczytać profili: {exc}") from exc
    if not isinstance(data, dict):
        raise ProfileError("Plik profili musi być obiektem JSON")
    apps = data.get("apps", {})
    if not isinstance(apps, dict):
        raise ProfileError("Pole apps musi być obiektem")
    profiles = {key: _parse_profile(key, raw) for key, raw in apps.items()}
    return profiles


class ProfileStore:
    """Profile w pamięci; przeładowanie następuje przy zmianie pliku."""

    def __init__(self, path: str | os.PathLike[str] | None) -> None:
        self._path = Path(path) if path else None
        self._mtime: float | None = None
        self._profiles: dict[str, AppProfile] = {}
        self._load()

    def _load(self) -> None:
        self._profiles = load_profiles(self._path)
        self._mtime = self._path.stat().st_mtime if self._path and self._path.exists() else None

    def _reload_if_changed(self) -> None:
        if self._path and self._path.exists():
            mtime = self._path.stat().st_mtime
            if mtime != self._mtime:
                self._load()
        elif self._profiles:
            self._profiles = {}
            self._mtime = None

    def get(self, key: str) -> AppProfile | None:
        self._reload_if_changed()
        return self._profiles.get(key)

    def all(self) -> dict[str, AppProfile]:
        self._reload_if_changed()
        return dict(self._profiles)
