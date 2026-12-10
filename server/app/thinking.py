"""Tryb rozumowania: capability per model, jawne wyłączanie i budżet.

Modele rozumujące potrafią wygenerować setki lub tysiące tokenów „myślenia”
przed odpowiedzią. Domyślnie Versus ma wysyłać jawne wyłączenie reasoning dla
znanych modeli (NVIDIA/Laguna), żeby zachowanie nie zależało od domyślnych
ustawień dostawcy.

Rejestr `REASONING_CAPABILITIES` jest jedynym źródłem prawdy o tym, jak dany
model przyjmuje reasoning:
- `effort` — top-level `reasoning_effort` (`none`/`low`/`medium`/`high`),
- `bool` — `chat_template_kwargs.enable_thinking` (`true`/`false`),
- brak wpisu — model nie obsługuje reasoning i nie dostaje żadnego parametru.

Starsze modele z `EDGE_THINKING_MODELS` nadal dostają generyczny
`reasoning_effort` (zgodność wsteczna, np. lokalny Qwen3).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

LEVELS = ("off", "short", "full")
SHORT_MAX_TOKENS = 1500
DEFAULT_REASONING_MAX_TOKENS = 1024
MIN_REASONING_MAX_TOKENS = 64
MAX_REASONING_MAX_TOKENS = 4096
MIN_ANSWER_TOKENS = 256

REASONING_FIELDS = frozenset({"reasoning_content", "reasoning", "reasoning_details"})

CapabilityKind = Literal["effort", "bool"]


@dataclass(frozen=True)
class ReasoningCapability:
    """Sposób sterowania reasoningiem w jednym modelu."""

    kind: CapabilityKind
    levels: dict[str, Any] = field(default_factory=dict)
    budget: bool = False
    max_budget: int = 0
    extra: dict[str, Any] = field(default_factory=dict)
    default_max_tokens: int = 0


EFFORT_LEVELS = {"off": "none", "short": "low", "full": "high"}
GENERIC_EFFORT = ReasoningCapability(kind="effort", levels=EFFORT_LEVELS)

# Dokładne identyfikatory modeli z selektora Versus.
REASONING_CAPABILITIES: dict[str, ReasoningCapability] = {
    # Ultra: API przyjmuje none/medium/high, nie low.
    "nvidia/nemotron-3-ultra-550b-a55b": ReasoningCapability(
        kind="effort",
        levels={"off": "none", "short": "medium", "full": "high"},
        budget=True,
        max_budget=32768,
    ),
    "nvidia/nemotron-3.5-super-vl-120b-a12b": ReasoningCapability(
        kind="effort",
        levels={"off": "none", "short": "low", "full": "high"},
    ),
    "nvidia/nemotron-3.5-bolt-e4b": ReasoningCapability(
        kind="bool",
        levels={"off": False, "short": True, "full": True},
    ),
    "poolside/laguna-xs-2.1": ReasoningCapability(
        kind="bool",
        levels={"off": False, "short": True, "full": True},
    ),
    # Groq: osobne pole `reasoning`; `reasoning_format=parsed` jest zgodne
    # z `reasoning_effort` i nie wrzuca myślenia do `content`.
    "qwen/qwen3.8-27b": ReasoningCapability(
        kind="effort",
        levels={"off": "none", "short": "low", "full": "high"},
        extra={"reasoning_format": "parsed"},
        default_max_tokens=2048,
    ),
}


def supports_thinking(model: str, prefixes: tuple[str, ...]) -> bool:
    name = model.lower()
    return any(name.startswith(prefix.lower()) for prefix in prefixes if prefix)


def capability_for(
    model: str, prefixes: tuple[str, ...] = ()
) -> ReasoningCapability | None:
    """Zwraca capability modelu; None oznacza „brak reasoning”."""
    exact = REASONING_CAPABILITIES.get(model.lower())
    if exact is not None:
        return exact
    if supports_thinking(model, prefixes):
        return GENERIC_EFFORT
    return None


def is_reasoning_active(level: str, model: str, prefixes: tuple[str, ...] = ()) -> bool:
    """Czy dla tego poziomu i modelu reasoning ma być w ogóle włączony."""
    return level in ("short", "full") and capability_for(model, prefixes) is not None


def _clamp_reasoning_max_tokens(value: int) -> int:
    return max(MIN_REASONING_MAX_TOKENS, min(int(value), MAX_REASONING_MAX_TOKENS))


def apply_thinking(
    level: str,
    model: str,
    prefixes: tuple[str, ...],
    params: dict[str, Any],
    reasoning_max_tokens: int = DEFAULT_REASONING_MAX_TOKENS,
) -> dict[str, Any]:
    """Zwraca kopię parametrów z jawnym reasoningiem dla znanego modelu.

    `off` jest wysyłane jawnie, także gdy model nie jest na liście prefiksów.
    Dzięki temu domyślne reasoning dostawcy nie włącza się przypadkiem.
    """
    out = dict(params)
    if level not in LEVELS:
        return out
    capability = capability_for(model, prefixes)
    if capability is None:
        return out

    if capability.kind == "bool":
        nested = out.get("chat_template_kwargs")
        kwargs = dict(nested) if isinstance(nested, dict) else {}
        kwargs["enable_thinking"] = bool(capability.levels[level])
        out["chat_template_kwargs"] = kwargs
        return out

    out["reasoning_effort"] = capability.levels[level]

    if level != "off":
        out.update(capability.extra)
        if capability.default_max_tokens and not isinstance(out.get("max_tokens"), int):
            out["max_tokens"] = min(capability.default_max_tokens, MAX_REASONING_MAX_TOKENS)

    if level == "short" and capability is GENERIC_EFFORT:
        # Zgodność wsteczna dla lokalnych modeli z EDGE_THINKING_MODELS.
        out["max_tokens"] = min(int(out.get("max_tokens", SHORT_MAX_TOKENS)), SHORT_MAX_TOKENS)

    if capability.budget and level != "off":
        budget = _clamp_reasoning_max_tokens(reasoning_max_tokens)
        budget = min(budget, capability.max_budget or budget)
        if level == "short":
            budget = max(MIN_REASONING_MAX_TOKENS, budget // 2)
        max_tokens = out.get("max_tokens")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int):
            max_tokens = SHORT_MAX_TOKENS if level == "short" else MAX_REASONING_MAX_TOKENS
        if max_tokens <= budget:
            # Budżet reasoning nie może zjeść całego limitu odpowiedzi.
            budget = max(MIN_REASONING_MAX_TOKENS, max_tokens - MIN_ANSWER_TOKENS)
        out["reasoning_budget"] = budget
        out["max_tokens"] = max_tokens

    return out


def strip_reasoning_fields(value: Any) -> Any:
    """Usuwa tekst reasoning z payloadu, zanim trafi do klienta.

    UI nie pokazuje reasoning, więc domyślnie nie przekazujemy go wcale.
    Funkcja jest rekurencyjna, bo dostawcy wkładają pole w `delta`, `message`
    albo w `reasoning_details`.
    """
    if isinstance(value, dict):
        return {
            key: strip_reasoning_fields(item)
            for key, item in value.items()
            if key not in REASONING_FIELDS
        }
    if isinstance(value, list):
        return [strip_reasoning_fields(item) for item in value]
    return value
