"""Fabryka rdzenia odpowiedzi dla profili booth/web.

Przełączenie NIM <-> lokalny mini PC to wyłącznie zmiana JSON profilu:
`provider`/`stt_provider` = "nim" albo "local" oraz opcjonalne `endpoint`/
`stt_endpoint`. Kod nie zawiera adresów ani kluczy.
"""

from __future__ import annotations

from .booth import BoothCorpus, BoothService, ExtractiveAnswerer, LLMAnswerer, LLMReranker
from .config import Settings
from .llm import OllamaClient
from .nvidia import NvidiaClient
from .profiles import AppProfile
from .stt import OpenAITranscriber, Transcriber, WhisperClient


def build_transcriber(profile: AppProfile, settings: Settings) -> Transcriber:
    if profile.stt_provider == "local":
        return WhisperClient(
            profile.stt_endpoint or settings.whisper_url, settings.request_timeout_s
        )
    endpoint = profile.stt_endpoint or (
        settings.nvidia_base_url.rstrip("/") + "/audio/transcriptions"
    )
    return OpenAITranscriber(
        endpoint,
        settings.nvidia_api_key,
        profile.stt_model or "whisper-1",
        settings.request_timeout_s,
    )


def build_answerer(profile: AppProfile, settings: Settings) -> ExtractiveAnswerer | LLMAnswerer:
    if settings.booth_answer_mode == "extractive":
        return ExtractiveAnswerer()
    if profile.provider == "nim":
        llm = NvidiaClient(
            profile.endpoint or settings.nvidia_base_url,
            settings.nvidia_api_key,
            settings.request_timeout_s,
            provider_label="NVIDIA",
        )
    else:
        llm = OllamaClient(
            profile.endpoint or settings.ollama_url, settings.request_timeout_s
        )
    return LLMAnswerer(llm)


def build_answer_service(
    profile: AppProfile, corpus: BoothCorpus, settings: Settings
) -> BoothService:
    answerer = build_answerer(profile, settings)
    reranker = None
    if settings.booth_rerank and isinstance(answerer, LLMAnswerer):
        reranker = LLMReranker(answerer.llm, "")
    return BoothService(
        corpus,
        transcriber=build_transcriber(profile, settings),
        answerer=answerer,
        reranker=reranker,
        max_transcript_chars=settings.booth_max_transcript_chars,
    )
