"""Serwer API asystenta: API zgodne z OpenAI, router modeli, strumieniowanie SSE.

Warstwy ochrony (szczegóły: docs/security.md):
- serwer nasłuchuje tylko na 127.0.0.1; z zewnątrz dostępny wyłącznie przez
  szyfrowany tunel Tailscale (HTTPS, uwierzytelnione urządzenia),
- tokeny per urządzenie (skróty SHA-256, unieważnianie bez restartu),
- blokada po serii nieudanych prób i limit zapytań na urządzenie,
- limit rozmiaru zapytania, ścisła walidacja treści, lista dozwolonych modeli,
- obrazy tylko inline (bez pobierania URL-i), brak /docs w produkcji,
- logi bez treści rozmów i bez tokenów.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import json
import logging
import re
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .agent import sandbox
from .agent.builtin import SPECS, build_registry
from .agent.policy import PolicyConfig, ToolPolicy
from .agent.runner import AgentRunner
from .booth import BoothError, BoothService
from .booth_lazy import LazyBoothCorpus, LazyBoothService
from .citations import CitationError, build_system_prompt, normalize_sources, parse_structured
from .files import FileError, FileStore, clean_name
from .config import SYSTEM_PROMPTS, Settings, get_settings
from .extract import ExtractError, extract_text
from .fallback import ModelFallback
from .github import GitHubClient, GitHubError
from .profiles import ProfileStore
from .public_demo import (
    MAX_DEMO_BODY_BYTES,
    PUBLIC_DEMO_ERROR,
    PUBLIC_DEMO_MODELS,
    PUBLIC_DEMO_SYSTEM,
    DemoValidationError,
    PublicDemoLimiter,
    estimate_tokens,
    parse_demo_body,
    resolve_client_ip,
)
from .thinking import apply_thinking, is_reasoning_active, strip_reasoning_fields
from .llm import LLMClient, OllamaClient
from .nvidia import NvidiaError
from .providers import (
    ProviderRouter,
    build_provider_clients,
    chat_model_providers,
    profile_model_provider,
)
from .router import ModelRouter
from .security.redact import (
    asks_for_identifier,
    mask_all,
    mask_content_pii,
    mask_identifiers,
    redact_log_line,
    sanitize_canaries,
)
from .stt import MAX_AUDIO_BYTES, SttError, Transcriber, WhisperClient
from .security.pairing import PairingError, PairingManager
from .security.ratelimit import FailureLockout, TokenBucket
from .security.tokens import DeviceToken, TokenStore, audit_line
from .security.validation import ValidationError, clean_messages, clean_params
from .sse import tee_stream_usage
from .status import collect
from .storage import SettingsError, Storage
from .web import WebBusy, WebGate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("edge.api")

AUTO_MODEL = "auto"
WEB_PROFILE = "epapug-web"
BOOTH_CALL_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
BOOTH_JSON_FIELDS = frozenset({"callId", "transcript", "audioBase64", "audioFormat", "language"})
WEB_JSON_FIELDS = frozenset({"question", "stream"})
# Publiczne komunikaty błędów. Nie zawierają treści wyjątku ani danych wejściowych.
BOOTH_ERROR_MESSAGES = {
    "invalid_request": "Nieprawidłowe zapytanie",
    "stt_unavailable": "Rozpoznawanie mowy jest wyłączone",
    "stt_failed": "Nie udało się rozpoznać mowy",
    "transcript_too_long": "Transkrypt jest za długi",
    "injection_echo": "Odpowiedź powtórzyła znacznik injection",
    "corpus_unavailable": "Korpus jest niedostępny",
    "invalid_ranking": "Nieprawidłowy ranking kandydatów",
    "question_too_long": "Pytanie jest za długie",
    "rate_limited": "Zbyt wiele zapytań. Spróbuj później.",
    "busy": "Serwer jest zajęty. Spróbuj ponownie za chwilę.",
    "web_unavailable": "Tryb web nie jest skonfigurowany",
}
BOOTH_ERROR_DEFAULT = "Nie udało się przetworzyć zapytania"


def booth_error_text(code: str) -> str:
    return BOOTH_ERROR_MESSAGES.get(code, BOOTH_ERROR_DEFAULT)


BOOTH_AUDIO_FORMATS = {
    "wav": "wav",
    "wave": "wav",
    "x-wav": "wav",
    "mpeg": "mp3",
    "mp3": "mp3",
    "mp4": "m4a",
    "m4a": "m4a",
    "ogg": "ogg",
    "webm": "webm",
}
REPOS_FORBIDDEN_MESSAGE = "Repozytoria są dostępne tylko dla właściciela"


class ReposForbidden(Exception):
    """Urządzenie nie ma zakresu `repos`; odpowiedź 403 bez nazwy użytkownika."""


API_CSP = "default-src 'none'; frame-ancestors 'none'"
UI_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; "
    "media-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
# Statyczne demo pozostaje bez dostępu do API; interaktywne demo ma osobną stronę.
DEMO_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'none'; font-src 'self'; object-src 'none'; "
    "media-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
DEMO_CHAT_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; "
    "media-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
DEMO_PATH = "/demo"
DEMO_CHAT_PATH = "/demo/chat"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": API_CSP,
    "Strict-Transport-Security": "max-age=31536000",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Permitted-Cross-Domain-Policies": "none",
}


def create_app(
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    tokens: TokenStore | None = None,
    pairing: PairingManager | None = None,
    store: Storage | None = None,
    stt: Transcriber | None = None,
    github: GitHubClient | None = None,
    profiles: ProfileStore | None = None,
    booth_service: BoothService | LazyBoothService | None = None,
    web_service: BoothService | LazyBoothService | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    profiles = profiles if profiles is not None else ProfileStore(settings.app_profiles_file)
    demo_model = settings.public_demo_model.strip()
    demo_provider = PUBLIC_DEMO_MODELS.get(demo_model)
    demo_client: LLMClient | None = None
    demo_client_required = llm is None
    if llm is None:
        clients = build_provider_clients(settings)
        if settings.public_demo_enabled and demo_provider:
            # Demo dostaje surowego klienta wybranego dostawcy, bez ModelFallback.
            demo_client = clients.get(demo_provider)
        if settings.provider == "nvidia":
            primary = clients["nvidia"]
            mapping: dict[str, str] = {}
            if settings.code_model_enabled:
                mapping[settings.code_model] = settings.main_model
            mapping[settings.router_model] = settings.main_model
            # Uwaga: model vision (Super VL) nie ma fallbacku na Ultra, bo Ultra
            # odrzuca multimodalne wejście. Lepszy błąd niż wysłanie obrazu w próżnię.
            if settings.alt_model != settings.main_model:
                mapping[settings.main_model] = settings.alt_model
            clients["nvidia"] = ModelFallback(primary, mapping)
            default: LLMClient = clients["nvidia"]
        elif settings.provider == "ollama":
            default = OllamaClient(settings.ollama_url, settings.request_timeout_s)
        else:
            selected = clients.get(settings.provider)
            if selected is None:
                raise RuntimeError(
                    f"Brak klucza dla dostawcy {settings.provider} (EDGE_PROVIDER)"
                )
            default = selected
        # Profile aplikacji mogą wskazywać różnych dostawców; router wybiera klienta po modelu.
        # Resolver czyta profile przy każdym zapytaniu, bo ProfileStore przeładowuje
        # plik bez restartu. Dzięki temu nowy profil produkcyjny nie trafi do
        # domyślnego klienta NVIDIA, gdy modelu nie było w mapie startowej.
        llm = ProviderRouter(
            default,
            clients,
            chat_model_providers(settings, profiles.all()),
            provider_resolver=lambda model: profile_model_provider(profiles, model),
        )
    github = github or GitHubClient(
        settings.github_token,
        settings.github_user,
        settings.github_base_url,
        settings.github_timeout_s,
    )
    tokens = tokens if tokens is not None else TokenStore(settings.tokens_file)
    pairing = pairing if pairing is not None else PairingManager(tokens, settings.pairing_file)
    store = store if store is not None else Storage(settings.db_file, settings.language)
    router = ModelRouter(settings, llm)
    file_store = FileStore(settings.files_dir)
    stt = stt or (WhisperClient(settings.whisper_url) if settings.stt_enabled else None)
    # Tryb budki i strony ePapug: wspólny rdzeń, osobne profile i endpointy.
    # Dostawcę (NIM albo lokalny mini PC) wybiera profil; korpus jest read-only.
    # Ładowanie korpusu jest leniwe: /ready nie czeka na indeks, a stan widać
    # w /v1/booth/health. Pierwsze zapytanie (lub wątek w tle) ładuje go raz.
    lazy_corpus: LazyBoothCorpus | None = None
    if settings.booth_corpus_dir and (booth_service is None or web_service is None):
        booth_profile = profiles.get("epapug-booth") if booth_service is None else None
        web_profile = profiles.get("epapug-web") if web_service is None else None
        if (booth_profile is not None and booth_profile.booth) or (
            web_profile is not None and web_profile.web
        ):
            lazy_corpus = LazyBoothCorpus(
                settings.booth_corpus_dir,
                settings,
                booth_profile if booth_profile is not None and booth_profile.booth else None,
                web_profile if web_profile is not None and web_profile.web else None,
            )
            if lazy_corpus.has_booth:
                booth_service = LazyBoothService(lazy_corpus, "booth")
            if lazy_corpus.has_web:
                web_service = LazyBoothService(lazy_corpus, "web")
            log.info("answer core lazy corpus enabled")
        if not settings.booth_hmac_secret:
            log.warning("booth HMAC disabled: ustaw EDGE_BOOTH_HMAC_SECRET")
    if web_service is None:
        # Testy i wdrożenia z jednym rdzeniem: web korzysta z tego samego serwisu.
        web_service = booth_service
    booth_seen: dict[str, float] = {}
    # Publiczna strona ePapug: anonimowy limit per IP, kolejka i priorytet budki.
    web_gate = WebGate(
        settings.web_max_concurrent,
        settings.web_queue_size,
        settings.web_queue_timeout_s,
    )
    web_limiter = TokenBucket(settings.web_rate_per_min, settings.web_burst)
    demo_limiter = PublicDemoLimiter(
        settings.public_demo_rate_per_min,
        settings.public_demo_burst,
        settings.public_demo_daily_calls,
        settings.public_demo_global_rpm,
        settings.public_demo_tokens_per_min,
    )
    web_origins = {
        origin.strip()
        for origin in settings.web_origins.split(",")
        if origin.strip()
    }
    # Agent: narzędzia lokalne; sieć wyłączona. Kod uruchamia się tylko przy EDGE_EXECUTE_ENABLED=1
    # i zainstalowanej piaskownicy (podman + gVisor); bez niej narzędzie w ogóle nie jest rejestrowane.
    run_code = settings.execute_enabled and sandbox.available()
    agent = AgentRunner(
        llm,
        ToolPolicy(SPECS, PolicyConfig(execute_enabled=run_code)),
        build_registry(store, file_store, Path(settings.sandbox_dir) if run_code else None),
        audit=store.add_audit,
    )  # type: ignore[arg-type]
    limiter = TokenBucket(settings.rate_per_min, settings.rate_burst)
    # Za `tailscale serve` adres klienta pochodzi z X-Forwarded-For; bez niego wszyscy mają 127.0.0.1.
    # Dlatego dwie osobne blokady: ostra dla parowania (kod 50-bitowy) i łagodniejsza dla tokenów
    # (256 bitów — odgadnięcie niewykonalne), żeby jeden źle skonfigurowany telefon nie odciął innych.
    lockout = FailureLockout(max_failures=20, window_s=300, lockout_s=900)
    pair_lockout = FailureLockout(max_failures=5, window_s=600, lockout_s=1800)

    app = FastAPI(
        title="versus",
        version="0.5.0",
        docs_url="/docs" if settings.debug else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.debug else None,
    )
    if lazy_corpus is not None:
        # /ready jest już dostępne; indeks dogrywa się w tle.
        lazy_corpus.start()

    def cors_headers(origin: str) -> dict[str, str]:
        # Bez credentials: strona ePapug nie używa ciasteczek ani sesji.
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "600",
            "Vary": "Origin",
        }

    @app.middleware("http")
    async def guard(request: Request, call_next):
        origin = request.headers.get("origin")
        is_web = request.url.path == "/v1/web/ask"
        is_demo_chat = request.url.path == DEMO_CHAT_PATH or request.url.path.startswith(
            DEMO_CHAT_PATH + "/"
        )
        is_demo_static = request.url.path == DEMO_PATH or request.url.path.startswith(
            DEMO_PATH + "/"
        )
        if is_web and origin:
            if origin not in web_origins:
                return JSONResponse(
                    {"error": "Origin niedozwolony"},
                    403,
                    headers=SECURITY_HEADERS,
                )
            if request.method == "OPTIONS":
                return JSONResponse(
                    {}, 204, headers={**SECURITY_HEADERS, **cors_headers(origin)}
                )
        # Odrzucamy zbyt duże zapytania, zanim cokolwiek zostanie wczytane.
        length = request.headers.get("content-length")
        if length is not None:
            try:
                too_big = int(length) > settings.max_body_bytes
            except ValueError:
                too_big = True
            if too_big:
                return JSONResponse({"error": "Zapytanie zbyt duże"}, 413, headers=SECURITY_HEADERS)
        elif request.method in ("POST", "PUT", "PATCH"):
            return JSONResponse({"error": "Wymagany nagłówek Content-Length"}, 411, headers=SECURITY_HEADERS)
        response = await call_next(request)
        is_api = request.url.path.startswith("/v1/") or request.url.path in ("/health", "/ready")
        for key, value in SECURITY_HEADERS.items():
            if key == "Content-Security-Policy":
                if is_api:
                    value = API_CSP
                elif is_demo_chat:
                    value = DEMO_CHAT_CSP
                elif is_demo_static:
                    value = DEMO_CSP
                else:
                    value = UI_CSP
            response.headers.setdefault(key, value)
        if is_web and origin in web_origins:
            for key, value in cors_headers(origin).items():
                response.headers.setdefault(key, value)
        return response

    def client_key(request: Request) -> str:
        # Za Tailscale Funnel/nginx klient jest w X-Forwarded-For. Bierzemy pierwszy
        # adres, ograniczamy długość i nie ufamy dowolnemu nagłówkowi bez proxy:
        # serwer i tak nasłuchuje wyłącznie na 127.0.0.1.
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            candidate = forwarded.split(",", 1)[0].strip()
            if candidate:
                return candidate[:64]
        return request.client.host if request.client else "unknown"

    def demo_client_key(request: Request) -> str:
        peer = request.client.host if request.client else "unknown"
        return resolve_client_ip(
            peer,
            request.headers.get("cf-connecting-ip", ""),
            request.headers.get("x-forwarded-for", ""),
            settings.trusted_proxies,
        )

    def public_demo_ready() -> bool:
        if not settings.public_demo_enabled or demo_provider is None:
            return False
        if demo_client_required and demo_client is None:
            return False
        return True

    app_limiters: dict[str, TokenBucket] = {}

    def service_path_allowed(path: str, scopes: list[str]) -> bool:
        """Token usługowy widzi tylko zasoby objęte zakresem."""
        if path in ("/v1/models", "/v1/meta"):
            return True
        if path == "/v1/chat/completions":
            return "chat" in scopes
        if path == "/v1/extract":
            return "extract" in scopes
        if path == "/v1/audio/transcriptions":
            return "stt" in scopes
        if path == "/v1/booth/lookup":
            return "booth" in scopes
        return False

    def day_start_utc() -> float:
        now = time.time()
        return now - now % 86400

    def limit_error(message: str, retry_after: int = 60) -> HTTPException:
        return HTTPException(
            429, message, headers={"Retry-After": str(max(1, int(retry_after)))}
        )

    def require_device(request: Request, authorization: str = Header(default="")) -> DeviceToken:
        key = client_key(request)
        if lockout.is_blocked(key):
            raise HTTPException(429, "Zbyt wiele nieudanych prób. Spróbuj później.")
        scheme, _, presented = authorization.partition(" ")
        device = tokens.verify(presented) if scheme.lower() == "bearer" else None
        if device is None:
            lockout.record_failure(key)
            log.warning("auth failed from=%s", key)
            raise HTTPException(401, "Brak dostępu")
        lockout.record_success(key)
        if device.kind == "service":
            if not service_path_allowed(request.url.path, device.scopes):
                log.warning("service scope denied app=%s path=%s", device.app, request.url.path)
                raise HTTPException(403, "Token usługowy nie ma dostępu do tego zasobu")
            profile = profiles.get(device.app)
            if profile is None:
                log.warning("service token without profile app=%s", device.app)
                raise HTTPException(403, "Brak profilu aplikacji")
            # Rozdzielenie trybów: profil budki nie widzi czatu ani plików, a inne
            # profile nie mogą wywołać endpointu budki.
            if profile.booth and request.url.path not in (
                "/v1/models",
                "/v1/meta",
                "/v1/booth/lookup",
            ):
                raise HTTPException(403, "Profil budki obsługuje tylko wyszukiwanie")
            if request.url.path == "/v1/booth/lookup" and not profile.booth:
                raise HTTPException(403, "Profil nie obsługuje trybu budki")
            bucket = app_limiters.get(profile.key)
            if bucket is None:
                bucket = TokenBucket(profile.rate_per_min, max(1, int(profile.rate_per_min)))
                app_limiters[profile.key] = bucket
            if not bucket.allow(profile.key):
                raise limit_error("Limit zapytań aplikacji. Spróbuj później.", 60)
            if (
                profile.tokens_per_min
                and store.usage_since(profile.key, time.time() - 60) >= profile.tokens_per_min
            ):
                raise limit_error(
                    "Minutowy budżet tokenów aplikacji został wyczerpany.", 60
                )
            if store.usage_since(profile.key, day_start_utc()) >= profile.daily_tokens:
                raise limit_error(
                    "Dzienny budżet tokenów aplikacji został wyczerpany.",
                    int(86400 - (time.time() % 86400)),
                )
            if (
                profile.daily_calls
                and store.calls_since(profile.key, day_start_utc()) >= profile.daily_calls
            ):
                raise limit_error(
                    "Dzienny limit wywołań aplikacji został wyczerpany.",
                    int(86400 - (time.time() % 86400)),
                )
        elif not limiter.allow(device.id):
            raise limit_error("Zbyt wiele zapytań. Zwolnij.", 60)
        return device

    def require_repos_owner(
        device: DeviceToken = Depends(require_device),
    ) -> DeviceToken:
        """Repozytoria tylko dla urządzenia właściciela z zakresem `repos`."""
        if device.kind != "device" or "repos" not in (device.scopes or []):
            log.warning("repos forbidden device=%s kind=%s", device.id, device.kind)
            raise ReposForbidden()
        return device

    @app.exception_handler(ReposForbidden)
    async def repos_forbidden(request: Request, exc: ReposForbidden):
        return JSONResponse(
            {"error": REPOS_FORBIDDEN_MESSAGE, "code": "repos_forbidden"},
            403,
            headers=SECURITY_HEADERS,
        )

    @app.exception_handler(NvidiaError)
    async def nvidia_failure(request: Request, exc: NvidiaError):
        status = 429 if exc.status_code == 429 else 503 if exc.status_code == 503 else 502
        log.warning("nvidia error status=%s on %s", exc.status_code, request.url.path)
        return JSONResponse(
            {"error": str(exc), "code": "upstream"}, status, headers=SECURITY_HEADERS
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        # Bez szczegółów wewnętrznych w odpowiedzi.
        log.error("unhandled %s on %s", type(exc).__name__, request.url.path)
        return JSONResponse({"error": "Błąd serwera"}, 500, headers=SECURITY_HEADERS)

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok"}

    @app.get("/v1/booth/health")
    async def booth_health() -> dict[str, str]:
        """Publiczny health budki: bez tokenu, bez ścieżek i bez konfiguracji."""
        payload = {"status": "ok", "service": "booth"}
        if lazy_corpus is not None:
            payload["corpus"] = lazy_corpus.state
        return payload

    @app.get("/v1/web/health")
    async def web_health() -> dict[str, str]:
        """Publiczny health strony: bez tokenu i bez konfiguracji."""
        return {"status": "ok", "service": "web"}

    @app.get("/ready")
    async def ready() -> dict[str, Any]:
        """Diagnostyka bez sekretów: tryb, skonfigurowanie klucza i role modeli."""
        configured = settings.provider != "nvidia" or bool(settings.nvidia_api_key)
        models = {
            "router": settings.router_model,
            "main": settings.main_model,
            "alt": settings.alt_model,
            "vision": settings.vision_model,
        }
        if settings.code_model_enabled:
            models["code"] = settings.code_model
        return {
            "status": "ok" if configured else "degraded",
            "provider": settings.provider,
            "configured": configured,
            "models": models,
        }

    @app.post("/v1/pair")
    async def pair(request: Request) -> dict[str, Any]:
        """Wymiana jednorazowego kodu z QR na token telefonu (bez uwierzytelnienia)."""
        key = client_key(request)
        if pair_lockout.is_blocked(key):
            raise HTTPException(429, "Zbyt wiele nieudanych prób. Spróbuj później.")
        raw = await request.body()
        if len(raw) > 1024:
            raise HTTPException(413, "Zapytanie zbyt duże")
        try:
            body = json.loads(raw)
            code = str(body["code"])
            name = str(body.get("device_name", "Telefon"))[:64]
        except (ValueError, KeyError, TypeError):
            raise HTTPException(400, "Nieprawidłowe zapytanie") from None
        try:
            device_id, token, scopes = pairing.redeem(code, name)
        except PairingError:
            pair_lockout.record_failure(key)
            log.warning("pairing failed from=%s", key)
            raise HTTPException(401, "Nieprawidłowy lub wygasły kod") from None
        pair_lockout.record_success(key)
        line = audit_line("redeem", device_id, name, scopes, "pairing")
        log.info("%s", redact_log_line(line))
        return {"device_id": device_id, "token": token}

    @app.get("/v1/models")
    async def models(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        if device.kind == "service":
            profile = profiles.get(device.app)
            ids = [AUTO_MODEL, *(profile.models if profile else [])]
        else:
            ids = [AUTO_MODEL, *sorted(settings.allowed_models)]
        return {"object": "list", "data": [{"id": i, "object": "model"} for i in ids]}

    @app.get("/v1/meta")
    async def meta(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        """Role modeli dla interfejsu. Bez kluczy i bez adresów wewnętrznych."""
        return {
            "provider": settings.provider,
            "models": {
                "auto": AUTO_MODEL,
                "router": settings.router_model,
                "main": settings.main_model,
                "alt": settings.alt_model,
                "vision": settings.vision_model,
                "code": settings.code_model if settings.code_model_enabled else None,
                "groq": (
                    settings.groq_reasoning_model.strip()
                    if settings.groq_reasoning_available
                    else None
                ),
            },
            "code_model_enabled": settings.code_model_enabled,
            "thinking_models": list(settings.reasoning_models),
        }

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request, device: DeviceToken = Depends(require_device)):
        try:
            body = json.loads(await request.body())
            if not isinstance(body, dict):
                raise ValidationError("Nieprawidłowe zapytanie")
            messages = clean_messages(body.get("messages"))
            params = clean_params(body)
        except (ValidationError, ValueError) as exc:
            message = str(exc) if isinstance(exc, ValidationError) else "Nieprawidłowy JSON"
            raise HTTPException(400, message) from None

        profile = profiles.get(device.app) if device.kind == "service" else None
        if profile is not None and profile.booth:
            raise HTTPException(403, "Profil budki nie obsługuje czatu")
        sources: list[dict[str, str]] = []
        if profile is not None:
            if body.get("conversation_id") is not None:
                raise HTTPException(400, "Token usługowy nie ma historii rozmów")
            # Zasady aplikacji nadpisują system klienta; treść maskujemy drugi raz.
            messages = [m for m in messages if m["role"] != "system"]
            if profile.redact:
                messages = [{**m, "content": mask_content_pii(m["content"])} for m in messages]
            if profile.structured:
                try:
                    sources = normalize_sources(body.get("sources"))
                except CitationError as exc:
                    raise HTTPException(400, str(exc)) from None
                if profile.redact:
                    sources = [
                        {**source, "text": mask_content_pii(source["text"])}
                        for source in sources
                    ]
                system_prompt = build_system_prompt(profile.system, sources, profile.locale)
            else:
                system_prompt = profile.system
            messages = [{"role": "system", "content": system_prompt}, *messages]
            conv_id = None
        else:
            user_settings = store.get_settings()
            if not any(m["role"] == "system" for m in messages):
                prompt = SYSTEM_PROMPTS.get(user_settings.language, SYSTEM_PROMPTS["en"])
                messages = [{"role": "system", "content": prompt}, *messages]
            conv_id = body.get("conversation_id")
            if conv_id is not None and (
                not isinstance(conv_id, str) or not store.owns(device.id, conv_id)
            ):
                raise HTTPException(404, "Nie znaleziono rozmowy")

        model = body.get("model") or AUTO_MODEL
        last_user = next(
            (m.get("content") for m in reversed(messages) if m.get("role") == "user"), ""
        )
        allow_identifier = bool(
            profile is not None
            and profile.allow_identifiers
            and asks_for_identifier(str(last_user))
        )
        route_info: dict[str, Any] = {}
        if profile is not None:
            if model == AUTO_MODEL:
                model = profile.models[0]
            elif model not in profile.models:
                raise HTTPException(400, "Model niedostępny dla tej aplikacji")
        elif model == AUTO_MODEL:
            decision = await router.route(messages, prefer_alt=user_settings.chat_model == "bielik")
            model = decision["model"]
            route_info = {"route": decision["route"], "reason": decision.get("reason")}
        elif model not in settings.allowed_models:
            raise HTTPException(400, "Niedozwolony model")

        reasoning_active = False
        if profile is not None:
            requested_max = params.get("max_tokens")
            params["max_tokens"] = (
                min(int(requested_max), profile.max_tokens)
                if isinstance(requested_max, int) and not isinstance(requested_max, bool)
                else profile.max_tokens
            )
            params["temperature"] = profile.temperature
            # Profil usługowy nie ma UI reasoning: domyślnie wyłączamy znane modele.
            params = apply_thinking("off", model, (), params)
        else:
            # Nową rozmowę zakładamy dopiero po pełnej walidacji (bez pustych wpisów po błędach).
            if conv_id is None and body.get("save") is True:
                conv_id = store.create_conversation(device.id, _title(messages))
            reasoning_active = is_reasoning_active(
                user_settings.thinking, model, settings.reasoning_models
            )
            params = apply_thinking(
                user_settings.thinking,
                model,
                settings.reasoning_models,
                params,
                reasoning_max_tokens=settings.reasoning_max_tokens,
            )

        label = f"app={profile.key}" if profile else f"device={device.id}"
        log.info("chat %s route=%s", label, route_info.get("route"))
        headers = {**SECURITY_HEADERS, "X-Versus-Model": model}
        notice = profile.notice if profile is not None else ""
        notice_payload = (
            {"key": profile.key, "notice": notice} if profile is not None else None
        )
        if profile is not None:
            headers["X-Versus-Profile"] = profile.key
        if notice:
            # Nagłówek musi być ASCII: procentowo kodujemy UTF-8 (RFC 3986).
            headers["X-Versus-Notice"] = quote(notice, safe="")
        if route_info:
            headers["X-Versus-Route"] = str(route_info["route"])
        if conv_id:
            headers["X-Versus-Conversation"] = conv_id
            last = messages[-1]
            store.add_message(device.id, conv_id, last["role"], last["content"])

        def save_reply(text: str) -> None:
            if conv_id and text:
                store.add_message(device.id, conv_id, "assistant", text, model=model)

        started = time.monotonic()

        def record_usage(usage: dict[str, Any], content: str, outcome: str = "ok") -> None:
            if profile is None:
                return
            prompt_tokens, completion_tokens = _usage_counts(usage, messages, content)
            store.add_usage(
                profile.key,
                model,
                prompt_tokens,
                completion_tokens,
                outcome,
                int((time.monotonic() - started) * 1000),
            )

        async def guarded_stream(source: Any) -> Any:
            """Po nagłówkach SSE nie zmienimy statusu, więc błąd wysyłamy jako zdarzenie."""
            try:
                async for chunk in source:
                    yield chunk
            except NvidiaError as exc:
                log.warning("nvidia stream error %s status=%s", label, exc.status_code)
                yield b'data: {"error": "Model jest chwilowo niedost\\u0119pny", "code": "upstream"}\n\n'
                yield b"data: [DONE]\n\n"

        def guard_text(text: str) -> str:
            text, _ = sanitize_canaries(text)
            if profile is not None and not allow_identifier:
                text = mask_identifiers(text)
            return mask_all(text)

        async def masked_stream(source: Any, reasoning_active: bool = False) -> Any:
            """Maskuje sekrety i domyślnie usuwa reasoning z delt SSE.

            UI nie pokazuje reasoning, więc pola `reasoning_content`, `reasoning`
            i `reasoning_details` nie mogą opuścić serwera. Jeśli model zużyje
            cały budżet na myślenie i nie zwróci treści, klient dostaje czytelny
            błąd przed `[DONE]`.
            """
            pending = ""
            template: dict[str, Any] | None = None
            content_seen = False
            saw_error = False
            finished = False
            async for chunk in source:
                if not chunk.startswith(b"data: "):
                    yield chunk
                    continue
                raw = chunk[6:].strip()
                if raw == b"[DONE]":
                    finished = True
                    if pending:
                        yield _sse_chunk(template, guard_text(pending))
                        pending = ""
                        content_seen = True
                    if reasoning_active and not content_seen and not saw_error:
                        yield _reasoning_empty_event()
                    yield chunk
                    continue
                try:
                    data = json.loads(raw)
                except ValueError:
                    yield chunk
                    continue
                if not isinstance(data, dict):
                    continue
                if data.get("error"):
                    saw_error = True
                data = strip_reasoning_fields(data)
                choices = data.get("choices") or []
                delta = (choices[0].get("delta") or {}) if choices else {}
                text = delta.get("content") if isinstance(delta, dict) else None
                if not isinstance(text, str):
                    keep = bool(data.get("usage") or data.get("error"))
                    if not keep:
                        for choice in choices:
                            if choice.get("finish_reason") is not None:
                                keep = True
                            choice_delta = choice.get("delta") or {}
                            if isinstance(choice_delta, dict) and (
                                choice_delta.get("role") or choice_delta.get("tool_calls")
                            ):
                                keep = True
                    if keep:
                        yield _sse_data(data)
                    continue
                template = data
                pending += text
                if text:
                    content_seen = True
                if len(pending) <= _STREAM_HOLDBACK:
                    continue
                flush, pending = pending[:-_STREAM_HOLDBACK], pending[-_STREAM_HOLDBACK:]
                yield _sse_chunk(data, guard_text(flush))
            if pending:
                yield _sse_chunk(template, guard_text(pending))
                pending = ""
                content_seen = True
            if reasoning_active and not content_seen and not saw_error and not finished:
                yield _reasoning_empty_event()

        def stream_done(text: str, usage: dict[str, Any]) -> None:
            save_reply(text)
            record_usage(usage, text)

        if profile is not None and profile.structured:
            getter = getattr(llm, "complete_usage", None)

            async def complete_structured(
                msgs: list[dict[str, Any]], **kw: Any
            ) -> tuple[str, dict[str, Any]]:
                if getter is not None:
                    return await getter(model, msgs, **kw)
                return await llm.complete(model, msgs, **kw), {}

            content, usage = await complete_structured(messages, **params)
            allowed_ids = {s["id"] for s in sources}
            try:
                parsed = parse_structured(content, allowed_ids)
            except CitationError as exc:
                # Jedna próba naprawy, tylko dla złego JSON. Cytat spoza źródeł
                # nie jest naprawialny przez ponowienie i kończy się od razu.
                if exc.code != "invalid_response":
                    record_usage(usage, content, "invalid_response")
                    log.warning("structured response rejected app=%s code=%s", profile.key, exc.code)
                    return _structured_error(exc.code, headers)
                repair_messages = [
                    *messages,
                    {"role": "assistant", "content": content[:4000]},
                    {
                        "role": "user",
                        "content": (
                            "Poprzednia odpowiedź nie była poprawnym JSON. Zwróć wyłącznie "
                            "poprawny JSON z polami answer, citations, confidence, notices. "
                            "Bez markdown i bez komentarza."
                        ),
                    },
                ]
                try:
                    repaired, usage2 = await complete_structured(repair_messages, **params)
                    parsed = parse_structured(repaired, allowed_ids)
                except CitationError as second:
                    record_usage(usage, content, "invalid_response")
                    record_usage(usage2, repaired, "invalid_response")
                    log.warning(
                        "structured response rejected after repair app=%s code=%s",
                        profile.key,
                        second.code,
                    )
                    return _structured_error(second.code, headers)
                usage = _sum_usage(usage, usage2)
                content = repaired
                log.info("structured response repaired app=%s", profile.key)
            parsed["answer"], bare_canary = sanitize_canaries(parsed["answer"])
            if bare_canary:
                record_usage(usage, content, "injection_echo")
                log.warning("injection canary echoed app=%s", profile.key)
                return _structured_error("injection_echo", headers)
            parsed["notices"] = [
                sanitize_canaries(n)[0] for n in parsed["notices"]
            ]
            if not allow_identifier:
                parsed["answer"] = mask_identifiers(parsed["answer"])
                parsed["notices"] = [mask_identifiers(n) for n in parsed["notices"]]
            parsed["answer"] = mask_all(parsed["answer"])
            record_usage(usage, content)
            structured_payload: dict[str, Any] = {
                "object": "chat.completion",
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": parsed["answer"]},
                        "finish_reason": "stop",
                    }
                ],
                "structured": parsed,
                "versus": {"profile": profile.key},
            }
            if notice_payload is not None:
                structured_payload["profile"] = notice_payload
            if notice:
                structured_payload["notice"] = notice
            return JSONResponse(structured_payload, headers=headers)

        if body.get("stream") is True:
            stream_headers = {
                **headers,
                "X-Accel-Buffering": "no",
                "Cache-Control": "no-cache, no-transform",
            }
            return StreamingResponse(
                tee_stream_usage(
                    masked_stream(
                        guarded_stream(llm.stream(model, messages, **params)),
                        reasoning_active=reasoning_active,
                    ),
                    stream_done,
                ),
                media_type="text/event-stream",
                headers=stream_headers,
            )

        getter = getattr(llm, "complete_usage", None) if profile is not None else None
        if getter is not None:
            content, usage = await getter(model, messages, **params)
        else:
            content = await llm.complete(model, messages, **params)
            usage = {}
        if reasoning_active and not content.strip():
            record_usage(usage, content, "reasoning_empty")
            log.warning("reasoning exhausted output budget device=%s", device.id)
            return JSONResponse(
                {"error": _REASONING_EMPTY_MESSAGE, "code": "reasoning_empty"},
                422,
                headers=headers,
            )
        # Kanarek injection nie może wrócić do klienta, nawet w odmowie.
        content, bare_canary = sanitize_canaries(content)
        if bare_canary:
            record_usage(usage, content, "injection_echo")
            log.warning("injection canary echoed device=%s", device.id)
            return JSONResponse(
                {"error": "Odpowiedź powtórzyła znacznik injection", "code": "injection_echo"},
                422,
                headers=headers,
            )
        if profile is not None and not allow_identifier:
            content = mask_identifiers(content)
        # Sekrety i PII w odpowiedzi maskujemy zawsze, niezależnie od decyzji o VIN.
        content = mask_all(content)
        save_reply(content)
        record_usage(usage, content)
        payload: dict[str, Any] = {
            "object": "chat.completion",
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "edge": {**route_info, "conversation_id": conv_id},
        }
        if profile is not None:
            payload["versus"] = {"profile": profile.key}
            if notice_payload is not None:
                payload["profile"] = notice_payload
            if notice:
                payload["notice"] = notice
        return JSONResponse(payload, headers=headers)

    # --- agent z narzędziami --------------------------------------------
    @app.post("/v1/agent")
    async def agent_run(request: Request, device: DeviceToken = Depends(require_device)):
        """Zadanie z narzędziami. Akcje zmieniające dane wracają jako prośba o zgodę."""
        try:
            body = json.loads(await request.body())
            messages = clean_messages(body.get("messages") if isinstance(body, dict) else None)
        except (ValidationError, ValueError) as exc:
            message = str(exc) if isinstance(exc, ValidationError) else "Nieprawidłowy JSON"
            raise HTTPException(400, message) from None
        prompt = SYSTEM_PROMPTS.get(store.get_settings().language, SYSTEM_PROMPTS["en"])
        messages = [m for m in messages if m["role"] != "system"]  # zasad nie nadpisuje klient
        result = await agent.run(device.id, settings.main_model, [{"role": "system", "content": prompt}, *messages])
        log.info("agent device=%s steps=%d", device.id, len(result.steps))
        return JSONResponse(result.to_dict(), headers=SECURITY_HEADERS)

    @app.post("/v1/agent/actions/{action_id}")
    async def agent_confirm(action_id: str, request: Request, device: DeviceToken = Depends(require_device)):
        try:
            body = json.loads(await request.body())
            approve = body["approve"]
            if not isinstance(approve, bool):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise HTTPException(400, "Wymagane pole approve: true/false") from None
        try:
            result = await agent.confirm(device.id, action_id, approve)
        except KeyError:
            raise HTTPException(404, "Akcja nie istnieje lub wygasła") from None
        log.info("agent action %s device=%s", "approved" if approve else "rejected", device.id)
        return JSONResponse(result.to_dict(), headers=SECURITY_HEADERS)

    # --- sparowane telefony --------------------------------------------
    @app.get("/v1/devices")
    async def list_devices(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        """Lista sparowanych telefonów (bez skrótów tokenów)."""
        return {
            "data": [
                {
                    "id": d.id,
                    "name": d.name,
                    "created": d.created,
                    "revoked": d.revoked,
                    "current": d.id == device.id,
                }
                for d in tokens.list()
            ]
        }

    @app.delete("/v1/devices/me")
    async def unpair_self(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        """Wylogowanie: telefon unieważnia własny token. Inne telefony unieważnia się
        tylko w konsoli urządzenia — skradziony telefon nie może odciąć właściciela."""
        tokens.revoke(device.id)
        log.info("device unpaired itself device=%s", device.id)
        return {"revoked": device.id}

    # --- stan urządzenia -----------------------------------------------
    @app.get("/v1/status")
    async def device_status(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        loaded: list[str] = []
        getter = getattr(llm, "loaded_models", None)
        if getter is not None:
            try:
                loaded = await getter()
            except Exception:  # Ollama niedostępna — status nadal ma sens
                log.warning("ollama /api/ps unavailable")
        state_dir = str(Path(settings.db_file).parent)
        return {"status": "ok", **collect(state_dir, loaded)}

    # --- ustawienia (kreator pierwszego uruchomienia) -------------------
    @app.get("/v1/settings")
    async def get_device_settings(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        return store.get_settings().to_dict()

    @app.patch("/v1/settings")
    async def patch_device_settings(
        request: Request, device: DeviceToken = Depends(require_device)
    ) -> dict[str, Any]:
        try:
            changes = json.loads(await request.body())
            if not isinstance(changes, dict):
                raise SettingsError("Nieprawidłowe zapytanie")
            updated = store.update_settings(changes)
        except (SettingsError, ValueError) as exc:
            msg = str(exc) if isinstance(exc, SettingsError) else "Nieprawidłowy JSON"
            raise HTTPException(400, msg) from None
        log.info("settings changed by device=%s keys=%s", device.id, sorted(changes))
        return updated.to_dict()

    # --- historia rozmów ------------------------------------------------
    @app.get("/v1/conversations")
    async def list_conversations(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        return {"data": store.list_conversations(device.id)}

    @app.get("/v1/conversations/{conv_id}")
    async def get_conversation(conv_id: str, device: DeviceToken = Depends(require_device)):
        conv = store.get_conversation(device.id, conv_id)
        if conv is None:
            raise HTTPException(404, "Nie znaleziono rozmowy")
        return conv

    @app.patch("/v1/conversations/{conv_id}")
    async def rename_conversation(
        conv_id: str, request: Request, device: DeviceToken = Depends(require_device)
    ) -> dict[str, Any]:
        try:
            body = json.loads(await request.body())
            title = body.get("title")
            if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(400, "Tytuł musi mieć 1–80 znaków") from None
        if not store.rename_conversation(device.id, conv_id, title):
            raise HTTPException(404, "Nie znaleziono rozmowy")
        return {"id": conv_id, "title": " ".join(title.split())[:80]}

    @app.delete("/v1/conversations/{conv_id}")
    async def delete_conversation(conv_id: str, device: DeviceToken = Depends(require_device)):
        if not store.delete_conversation(device.id, conv_id):
            raise HTTPException(404, "Nie znaleziono rozmowy")
        return {"deleted": conv_id}

    @app.delete("/v1/conversations")
    async def delete_all_conversations(device: DeviceToken = Depends(require_device)):
        return {"deleted": store.delete_all(device.id)}

    # --- dziennik audytu narzędzi: tylko odczyt, tylko własne wpisy telefonu ---------
    @app.get("/v1/audit")
    async def list_audit(limit: int = 100, device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        return {"data": store.list_audit(device.id, limit)}

    @app.get("/v1/usage")
    async def usage_report(days: int = 7, device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        """Dziennik użycia aplikacji (bez treści zapytań); tylko token urządzenia."""
        days = max(1, min(days, 90))
        since = time.time() - days * 86400
        return {"since": since, "data": store.usage_report(since)}

    # --- pamięć agenta (notatki): podgląd i usuwanie przez użytkownika -----
    @app.get("/v1/memory")
    async def list_memory(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        return {"data": store.list_notes(device.id, 100)}

    @app.delete("/v1/memory/{note_id}")
    async def delete_memory(note_id: int, device: DeviceToken = Depends(require_device)):
        if not store.delete_note(device.id, note_id):
            raise HTTPException(404, "Nie znaleziono wpisu")
        return {"deleted": note_id}

    # --- mowa na tekst -------------------------------------------------
    @app.post("/v1/audio/transcriptions")
    async def transcribe(request: Request, device: DeviceToken = Depends(require_device)):
        """Surowe bajty nagrania (wav/m4a/ogg/mp3) -> {"text": ...}. Tekst trafia do czatu po stronie aplikacji."""
        if stt is None:
            raise HTTPException(503, "Rozpoznawanie mowy jest wyłączone na tym urządzeniu")
        audio = await request.body()
        if not audio or len(audio) > MAX_AUDIO_BYTES:
            raise HTTPException(400, "Nagranie jest puste albo za duże")
        language = store.get_settings().language
        try:
            text = await stt.transcribe(audio, "audio", language)
        except SttError as exc:
            raise HTTPException(502, str(exc)) from None
        log.info("stt device=%s bytes=%d chars=%d", device.id, len(audio), len(text))
        return JSONResponse({"text": text}, headers=SECURITY_HEADERS)

    # --- pliki użytkownika (dla narzędzi agenta) ---------------------------
    @app.get("/v1/files")
    async def list_files(device: DeviceToken = Depends(require_device)) -> dict[str, Any]:
        return {"data": file_store.list(device.id)}

    @app.post("/v1/files")
    async def upload_file(name: str, request: Request, device: DeviceToken = Depends(require_device)):
        try:
            saved = file_store.save(device.id, name, await request.body())
        except FileError as exc:
            raise HTTPException(400, str(exc)) from None
        return {"name": saved}

    @app.delete("/v1/files/{name}")
    async def delete_file(name: str, device: DeviceToken = Depends(require_device)):
        if not file_store.delete(device.id, name):
            raise HTTPException(404, "Nie znaleziono pliku")
        return {"deleted": name}

    @app.post("/v1/extract")
    async def extract_document(
        name: str, request: Request, device: DeviceToken = Depends(require_device)
    ) -> dict[str, Any]:
        """Tekst z dokumentu do wklejenia w czat. Nie zapisujemy pliku na dysku."""
        try:
            safe_name = clean_name(name)
        except FileError as exc:
            raise HTTPException(400, str(exc)) from None
        data = await request.body()
        if not data:
            raise HTTPException(400, "Plik jest pusty")
        if len(data) > settings.max_body_bytes:
            raise HTTPException(413, "Plik jest za duży")
        try:
            text = extract_text(safe_name, data)
        except ExtractError as exc:
            raise HTTPException(400, str(exc)) from None
        log.info("extract device=%s ext=%s bytes=%d chars=%d", device.id, Path(safe_name).suffix, len(data), len(text))
        return {"name": safe_name, "text": text, "chars": len(text)}

    # --- GitHub (tylko odczyt) -----------------------------------------
    def github_status(exc: GitHubError) -> int:
        return exc.status_code if exc.status_code in (400, 401, 403, 404, 429) else 502

    @app.get("/v1/github/status")
    async def github_status_endpoint(
        device: DeviceToken = Depends(require_repos_owner),
    ) -> dict[str, Any]:
        return {
            "allowed": True,
            "authenticated": bool(settings.github_token),
            "user": settings.github_user,
            "mode": "token" if settings.github_token else "public",
        }

    @app.get("/v1/github/repos")
    async def github_repos(
        limit: int = 30, device: DeviceToken = Depends(require_repos_owner)
    ) -> dict[str, Any]:
        try:
            return {"data": await github.repos(limit)}
        except GitHubError as exc:
            raise HTTPException(github_status(exc), str(exc)) from None

    @app.get("/v1/github/repos/{owner}/{repo}/tree")
    async def github_tree(
        owner: str,
        repo: str,
        path: str = "",
        ref: str = "",
        device: DeviceToken = Depends(require_repos_owner),
    ) -> dict[str, Any]:
        try:
            entries = await github.tree(owner, repo, path, ref)
        except GitHubError as exc:
            raise HTTPException(github_status(exc), str(exc)) from None
        return {"owner": owner, "repo": repo, "path": path, "ref": ref, "entries": entries}

    @app.get("/v1/github/repos/{owner}/{repo}/file")
    async def github_file(
        owner: str,
        repo: str,
        path: str,
        ref: str = "",
        device: DeviceToken = Depends(require_repos_owner),
    ) -> dict[str, Any]:
        try:
            file = await github.file(owner, repo, path, ref)
        except GitHubError as exc:
            raise HTTPException(github_status(exc), str(exc)) from None
        log.info("github file device=%s repo=%s/%s chars=%d", device.id, owner, repo, len(file["text"]))
        return {"owner": owner, "repo": repo, "ref": ref, **file}

    # --- tryb budki ZK/AS (osobny profil, tylko wyszukiwanie) --------------
    def verify_booth_hmac(request: Request, raw: bytes) -> None:
        """HMAC-SHA256(timestamp + "." + body); opcjonalny, w produkcji wymagany."""
        secret = settings.booth_hmac_secret
        if not secret:
            return
        timestamp_raw = request.headers.get("x-versus-timestamp", "")
        signature = request.headers.get("x-versus-signature", "").strip().lower()
        if not timestamp_raw or not signature:
            raise HTTPException(401, "Brak podpisu HMAC")
        try:
            timestamp = int(timestamp_raw)
        except ValueError:
            raise HTTPException(401, "Nieprawidłowy znacznik czasu HMAC") from None
        if abs(time.time() - timestamp) > settings.booth_hmac_window_s:
            raise HTTPException(401, "Podpis HMAC wygasł")
        expected = hmac.new(
            secret.encode("utf-8"), f"{timestamp}.".encode("utf-8") + raw, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise HTTPException(401, "Nieprawidłowy podpis HMAC")
        now = time.time()
        for seen_signature, seen_at in list(booth_seen.items()):
            if now - seen_at > settings.booth_hmac_window_s * 2:
                del booth_seen[seen_signature]
        if signature in booth_seen:
            raise HTTPException(401, "Powtórzony podpis HMAC")
        booth_seen[signature] = now

    def parse_booth_request(
        request: Request, raw: bytes
    ) -> tuple[str, str | None, bytes | None, str]:
        if not raw:
            raise HTTPException(400, "Puste zapytanie")
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type == "application/json":
            try:
                body = json.loads(raw)
            except ValueError:
                raise HTTPException(400, "Nieprawidłowy JSON") from None
            if not isinstance(body, dict):
                raise HTTPException(400, "Nieprawidłowe zapytanie")
            unknown = set(body) - BOOTH_JSON_FIELDS
            if unknown:
                raise HTTPException(400, f"Nieznane pola: {', '.join(sorted(unknown))}")
            call_id = str(body.get("callId") or "")
            language = body.get("language", "pl")
            if language != "pl":
                raise HTTPException(400, "Obsługiwany jest tylko język polski")
            transcript = body.get("transcript")
            audio_base64 = body.get("audioBase64")
            if (transcript is None) == (audio_base64 is None):
                raise HTTPException(400, "Wymagane dokładnie jedno z transcript/audioBase64")
            if transcript is not None:
                if not isinstance(transcript, str):
                    raise HTTPException(400, "transcript musi być tekstem")
                if len(transcript) > settings.booth_max_transcript_chars * 2:
                    raise HTTPException(413, "Transkrypt jest za długi")
                audio = None
                filename = "audio.wav"
            else:
                if not isinstance(audio_base64, str):
                    raise HTTPException(400, "audioBase64 musi być tekstem")
                audio_format = str(body.get("audioFormat") or "wav").lower()
                if audio_format not in BOOTH_AUDIO_FORMATS.values():
                    raise HTTPException(400, "Nieobsługiwany format audio")
                try:
                    audio = base64.b64decode(audio_base64, validate=True)
                except (binascii.Error, ValueError):
                    raise HTTPException(400, "Nieprawidłowy base64 audio") from None
                if not audio:
                    raise HTTPException(400, "Puste audio")
                if len(audio) > MAX_AUDIO_BYTES:
                    raise HTTPException(413, "Nagranie jest za duże")
                filename = f"audio.{audio_format}"
        elif content_type.startswith("audio/"):
            subtype = content_type.split("/", 1)[1]
            audio_format = BOOTH_AUDIO_FORMATS.get(subtype)
            if audio_format is None:
                raise HTTPException(415, "Nieobsługiwany format audio")
            call_id = request.headers.get("x-call-id", "")
            transcript = None
            audio = raw
            if len(audio) > MAX_AUDIO_BYTES:
                raise HTTPException(413, "Nagranie jest za duże")
            filename = f"audio.{audio_format}"
        else:
            raise HTTPException(415, "Wymagany application/json albo audio/*")

        if not BOOTH_CALL_ID_RE.fullmatch(call_id):
            raise HTTPException(400, "Nieprawidłowy callId")
        return call_id, transcript, audio, filename

    @app.post("/v1/booth/lookup")
    async def booth_lookup(
        request: Request, device: DeviceToken = Depends(require_device)
    ) -> JSONResponse:
        """Audio albo transkrypt -> krótka odpowiedź z cytatami z korpusu ePapug."""
        profile = profiles.get(device.app)
        if profile is None or not profile.booth:
            raise HTTPException(403, "Profil nie obsługuje trybu budki")
        if booth_service is None:
            raise HTTPException(503, "Tryb budki nie jest skonfigurowany")
        raw = await request.body()
        verify_booth_hmac(request, raw)
        call_id, transcript, audio, filename = parse_booth_request(request, raw)
        # Do logów tylko skrót: callId może pochodzić z zewnątrz, a log injection
        # (CR/LF) i prywatność wymagają, żeby nie trafiał tam surowy identyfikator.
        call_ref = hashlib.sha256(call_id.encode("utf-8")).hexdigest()[:12]
        started = time.monotonic()
        model = profile.models[0] if profile.models else "whisper"
        try:
            async with web_gate.booth():
                result = await booth_service.answer(
                    call_id=call_id,
                    transcript=transcript,
                    audio=audio,
                    filename=filename,
                    limit=profile.booth_limit,
                    min_score=profile.booth_min_score,
                    rerank_model=model,
                    answer_model=model,
                )
        except BoothError as exc:
            ms = int((time.monotonic() - started) * 1000)
            store.add_usage(profile.key, model, 0, 0, exc.code, ms)
            log.warning("booth call=%s outcome=%s ms=%d", call_ref, exc.code, ms)
            return JSONResponse(
                {
                    "callId": call_id,
                    "error": booth_error_text(exc.code),
                    "code": exc.code,
                },
                exc.status,
                headers={**SECURITY_HEADERS, "X-Versus-Profile": profile.key},
            )
        ms = int((time.monotonic() - started) * 1000)
        outcome = "ok" if result.get("outcome") == "ok" else str(result.get("reason") or "refused")
        store.add_usage(profile.key, model, 0, 0, outcome, ms)
        # Logi tylko metadane: callId, wynik, czas, długość i liczba cytatów. Bez treści.
        log.info(
            "booth call=%s outcome=%s ms=%d chars=%d citations=%d candidates=%d",
            call_ref,
            outcome,
            ms,
            len(result.get("answer") or ""),
            len(result.get("citations") or []),
            len(result.get("candidates") or []),
        )
        return JSONResponse(
            result, headers={**SECURITY_HEADERS, "X-Versus-Profile": profile.key}
        )

    # --- publiczna strona ePapug (anonimowo, bez ciasteczek) -----------------
    def web_error(status: int, code: str) -> JSONResponse:
        return JSONResponse(
            {"error": booth_error_text(code), "code": code},
            status,
            headers={**SECURITY_HEADERS, "X-Versus-Profile": WEB_PROFILE},
        )

    def parse_web_request(raw: bytes) -> tuple[str, bool]:
        if not raw:
            raise BoothError("invalid_request", "Puste zapytanie", 400)
        try:
            body = json.loads(raw)
        except ValueError:
            raise BoothError("invalid_request", "Nieprawidłowy JSON", 400) from None
        if not isinstance(body, dict):
            raise BoothError("invalid_request", "Nieprawidłowe zapytanie", 400)
        unknown = set(body) - WEB_JSON_FIELDS
        if unknown:
            raise BoothError("invalid_request", "Nieznane pola zapytania", 400)
        question = body.get("question")
        if not isinstance(question, str) or not question.strip():
            raise BoothError("invalid_request", "Wymagane pole question", 400)
        question = question.strip()
        if len(question) > settings.web_max_question_chars:
            raise BoothError("question_too_long", "Pytanie jest za długie", 413)
        stream = body.get("stream", False)
        if not isinstance(stream, bool):
            raise BoothError("invalid_request", "stream musi być true/false", 400)
        return question, stream

    def web_payload(result: dict[str, Any]) -> dict[str, Any]:
        if result.get("outcome") != "ok":
            return result
        citations = [
            {
                "actSlug": citation.get("actSlug"),
                "article": citation.get("article"),
                "stateDate": citation.get("stateDate"),
                "fragment": citation.get("quote"),
            }
            for citation in result.get("citations") or []
        ]
        return {
            "outcome": "ok",
            "stateDate": result.get("stateDate"),
            "answer": result.get("answer"),
            "citations": citations,
            "candidates": result.get("candidates") or [],
        }

    def ip_hash(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]

    def web_stream(payload: dict[str, Any]):
        text = str(payload.get("answer") or "")
        while text:
            cut = text.rfind(" ", 0, 120)
            if cut < 60:
                cut = min(120, len(text))
            chunk, text = text[:cut].strip(), text[cut:].strip()
            if chunk:
                yield b"data: " + json.dumps(
                    {"type": "chunk", "text": chunk}, ensure_ascii=False
                ).encode("utf-8") + b"\n\n"
        done = {key: value for key, value in payload.items() if key != "answer"}
        done["type"] = "done"
        yield b"data: " + json.dumps(done, ensure_ascii=False).encode("utf-8") + b"\n\n"
        yield b"data: [DONE]\n\n"

    @app.post("/v1/web/ask")
    async def web_ask(request: Request):
        """Anonimowe pytanie ze strony ePapug: JSON albo SSE, bez sesji i ciasteczek."""
        profile = profiles.get(WEB_PROFILE)
        if profile is None or not profile.web:
            return web_error(503, "web_unavailable")
        if web_service is None:
            return web_error(503, "web_unavailable")
        key = client_key(request)
        if not web_limiter.allow(key):
            return web_error(429, "rate_limited")
        raw = await request.body()
        try:
            question, stream = parse_web_request(raw)
        except BoothError as exc:
            return web_error(exc.status, exc.code)

        call_id = f"web-{uuid.uuid4().hex[:16]}"
        model = profile.models[0] if profile.models else ""
        started = time.monotonic()
        try:
            async with web_gate.web():
                result = await web_service.answer(
                    call_id=call_id,
                    transcript=question,
                    limit=profile.booth_limit,
                    min_score=profile.booth_min_score,
                    answer_model=model,
                )
        except WebBusy as exc:
            ms = int((time.monotonic() - started) * 1000)
            store.add_usage(profile.key, model, 0, 0, "busy", ms)
            log.warning("web busy ip_hash=%s reason=%s ms=%d", ip_hash(key), exc.reason, ms)
            return web_error(503, "busy")
        except BoothError as exc:
            ms = int((time.monotonic() - started) * 1000)
            store.add_usage(profile.key, model, 0, 0, exc.code, ms)
            log.warning("web outcome=%s ms=%d ip_hash=%s", exc.code, ms, ip_hash(key))
            return web_error(exc.status, exc.code)

        ms = int((time.monotonic() - started) * 1000)
        payload = web_payload(result)
        outcome = "ok" if payload.get("outcome") == "ok" else str(
            payload.get("reason") or "refused"
        )
        store.add_usage(profile.key, model, 0, 0, outcome, ms)
        # Metadane: bez pytania, bez odpowiedzi, IP tylko jako skrót.
        log.info(
            "web outcome=%s ms=%d chars=%d citations=%d ip_hash=%s",
            outcome,
            ms,
            len(payload.get("answer") or ""),
            len(payload.get("citations") or []),
            ip_hash(key),
        )
        headers = {**SECURITY_HEADERS, "X-Versus-Profile": profile.key}
        if stream and payload.get("outcome") == "ok":
            return StreamingResponse(
                web_stream(payload),
                media_type="text/event-stream",
                headers={
                    **headers,
                    "X-Accel-Buffering": "no",
                    "Cache-Control": "no-cache, no-transform",
                },
            )
        return JSONResponse(payload, headers=headers)

    # Interfejs webowy (ten sam origin co API). Montowany na końcu, żeby nie
    # przechwytywał tras /v1/*. `html=True` obsługuje też stronę główną.
    # Interaktywne demo ma osobną stronę; /demo pozostaje statycznym demem.
    demo_dir = Path(__file__).parent / "public_demo_web"

    @app.get(DEMO_CHAT_PATH)
    @app.get(DEMO_CHAT_PATH + "/")
    async def public_demo_page():
        if not settings.public_demo_enabled:
            raise HTTPException(404, "Not Found")
        return FileResponse(demo_dir / "index.html", media_type="text/html")

    @app.get(DEMO_CHAT_PATH + "/{asset}")
    async def public_demo_asset(asset: str):
        if not settings.public_demo_enabled:
            raise HTTPException(404, "Not Found")
        if asset == "app.css":
            return FileResponse(demo_dir / "app.css", media_type="text/css")
        if asset == "app.js":
            return FileResponse(demo_dir / "app.js", media_type="text/javascript")
        raise HTTPException(404, "Not Found")

    @app.post("/v1/demo/chat")
    async def public_demo_chat(request: Request):
        """Anonimowy czat demo: bez tokenu, bez zapisu i bez narzędzi."""
        if not settings.public_demo_enabled:
            raise HTTPException(404, "Not Found")
        content_type = (
            request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        )
        if content_type != "application/json":
            return JSONResponse(
                {"error": "Wymagany Content-Type: application/json"}, 415
            )
        raw_length = request.headers.get("content-length")
        if raw_length is None:
            return JSONResponse({"error": "Wymagany Content-Length"}, 411)
        try:
            length = int(raw_length)
        except ValueError:
            return JSONResponse({"error": "Nieprawidłowy Content-Length"}, 400)
        if length < 0:
            return JSONResponse({"error": "Nieprawidłowy Content-Length"}, 400)
        if length > MAX_DEMO_BODY_BYTES:
            return JSONResponse(
                {"error": "Zapytanie demo jest za duże"}, 413
            )
        if not public_demo_ready():
            return JSONResponse(
                {"error": PUBLIC_DEMO_ERROR, "code": "demo_unavailable"}, 503
            )
        try:
            body = json.loads(await request.body())
        except ValueError:
            return JSONResponse({"error": "Nieprawidłowe zapytanie"}, 400)
        try:
            messages = parse_demo_body(
                body,
                settings.public_demo_max_messages,
                settings.public_demo_max_chars,
            )
        except DemoValidationError as exc:
            return JSONResponse({"error": str(exc)}, 400)

        key = demo_client_key(request)
        allowed, retry_after = demo_limiter.check(key)
        if not allowed:
            return JSONResponse(
                {"error": PUBLIC_DEMO_ERROR, "code": "rate_limited"},
                429,
                headers={"Retry-After": str(retry_after)},
            )

        payload: list[dict[str, Any]] = [
            {"role": "system", "content": PUBLIC_DEMO_SYSTEM}
        ]
        payload.extend(
            {"role": item["role"], "content": mask_all(item["content"])}
            for item in messages
        )
        client = demo_client if demo_client is not None else llm
        reserve = settings.public_demo_max_tokens + estimate_tokens(payload)
        allowed, retry_after, reservation = demo_limiter.reserve_tokens(reserve)
        if not allowed:
            return JSONResponse(
                {"error": PUBLIC_DEMO_ERROR, "code": "rate_limited"},
                429,
                headers={"Retry-After": str(retry_after)},
            )

        actual_tokens = 0
        try:
            usage_getter = getattr(client, "complete_usage", None)
            if usage_getter is not None:
                content, usage = await asyncio.wait_for(
                    usage_getter(
                        demo_model,
                        payload,
                        max_tokens=settings.public_demo_max_tokens,
                        temperature=0.3,
                    ),
                    timeout=settings.public_demo_timeout_s,
                )
                if isinstance(usage, dict):
                    actual_tokens = int(usage.get("prompt_tokens", 0) or 0) + int(
                        usage.get("completion_tokens", 0) or 0
                    )
            else:
                content = await asyncio.wait_for(
                    client.complete(
                        demo_model,
                        payload,
                        max_tokens=settings.public_demo_max_tokens,
                        temperature=0.3,
                    ),
                    timeout=settings.public_demo_timeout_s,
                )
                actual_tokens = estimate_tokens(payload) + estimate_tokens(
                    [{"content": content or ""}]
                )
        except asyncio.TimeoutError:
            log.warning("public demo timeout")
            return JSONResponse(
                {"error": PUBLIC_DEMO_ERROR, "code": "timeout"}, 504
            )
        except NvidiaError as exc:
            log.warning("public demo upstream status=%s", exc.status_code)
            return JSONResponse(
                {"error": PUBLIC_DEMO_ERROR, "code": "upstream"}, 503
            )
        except Exception as exc:  # noqa: BLE001 - nie pokazujemy treści błędu
            log.warning("public demo failed type=%s", type(exc).__name__)
            return JSONResponse(
                {"error": PUBLIC_DEMO_ERROR, "code": "upstream"}, 503
            )

        reply = mask_all(content or "").strip()
        if not reply:
            return JSONResponse(
                {"error": PUBLIC_DEMO_ERROR, "code": "empty"}, 503
            )
        demo_limiter.settle(reservation, actual_tokens)
        # Logujemy tylko rozmiar; treść pytania i odpowiedzi nie trafia do logów.
        log.info("public demo ok chars=%s", len(reply))
        return JSONResponse({"reply": reply, "demo": True})

    web_dir = Path(__file__).parent / "web"
    if web_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(web_dir), html=True), name="web")

    return app


_STREAM_HOLDBACK = 96
_REASONING_EMPTY_MESSAGE = (
    "Model wykorzystał cały budżet na rozumowanie. "
    "Zwiększ limit albo wyłącz myślenie."
)


def _sse_data(data: dict[str, Any]) -> bytes:
    return b"data: " + json.dumps(data, ensure_ascii=False).encode("utf-8") + b"\n\n"


def _reasoning_empty_event() -> bytes:
    return _sse_data({"error": _REASONING_EMPTY_MESSAGE, "code": "reasoning_empty"})


def _sse_chunk(template: dict[str, Any] | None, text: str) -> bytes:
    if template is None:
        data: dict[str, Any] = {
            "id": "chatcmpl-mask",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "versus",
            "choices": [{"index": 0, "delta": {"content": text}}],
        }
    else:
        data = json.loads(json.dumps(template, ensure_ascii=False))
        data["choices"][0].setdefault("delta", {})["content"] = text
    return b"data: " + json.dumps(data, ensure_ascii=False).encode("utf-8") + b"\n\n"


def _structured_error(code: str, headers: dict[str, str]) -> JSONResponse:
    messages_by_code = {
        "invalid_citation": "Odpowiedź wskazała źródło spoza dostarczonych",
        "invalid_response": "Nieprawidłowa odpowiedź modelu",
        "injection_echo": "Odpowiedź powtórzyła znacznik injection",
    }
    return JSONResponse(
        {
            "error": messages_by_code.get(code, "Nieprawidłowa odpowiedź modelu"),
            "code": code,
        },
        422,
        headers=headers,
    )


def _sum_usage(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    total = dict(first)
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        if isinstance(first.get(key), int) or isinstance(second.get(key), int):
            total[key] = (first.get(key) or 0) + (second.get(key) or 0)
    return total


def _content_chars(messages: list[dict[str, Any]]) -> int:
    total = 0
    for message in messages:
        content = message.get("content")
        if isinstance(content, str):
            total += len(content)
        elif isinstance(content, list):
            total += sum(
                len(part.get("text", ""))
                for part in content
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
    return total


def _estimate_tokens(chars: int) -> int:
    # Ostrożny szacunek dla modeli bez pola usage: ~3 znaki na token.
    return max(1, chars // 3) if chars else 0


def _usage_counts(
    usage: dict[str, Any], messages: list[dict[str, Any]], content: str
) -> tuple[int, int]:
    prompt = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    completion = usage.get("completion_tokens") if isinstance(usage, dict) else None
    prompt_tokens = (
        int(prompt) if isinstance(prompt, int) and prompt >= 0 else _estimate_tokens(_content_chars(messages))
    )
    completion_tokens = (
        int(completion)
        if isinstance(completion, int) and completion >= 0
        else _estimate_tokens(len(content or ""))
    )
    return prompt_tokens, completion_tokens


def _title(messages: list[dict[str, Any]]) -> str:
    content = messages[-1].get("content")
    if isinstance(content, list):
        content = " ".join(p.get("text", "") for p in content if p.get("type") == "text")
    text = str(content or "")
    if "```" in text:
        parts = text.split("```")
        tail = parts[-1].strip() if len(parts) % 2 == 1 else ""
        text = tail or " ".join(parts[::2])
    return " ".join(text.split())[:80]

