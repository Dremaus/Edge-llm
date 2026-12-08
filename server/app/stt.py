"""Rozpoznawanie mowy: klient lokalnej usługi whisper.cpp (whisper-server na localhost)."""

from __future__ import annotations

from typing import Protocol

import httpx

MAX_AUDIO_BYTES = 25 * 1024 * 1024


class SttError(RuntimeError):
    pass


class SttTimeout(SttError):
    """Usługa mowy nie odpowiedziała w budżecie czasu."""


class Transcriber(Protocol):
    async def transcribe(self, audio: bytes, filename: str, language: str) -> str: ...


class WhisperClient:
    def __init__(self, base_url: str, timeout_s: float = 120) -> None:
        self._url = base_url.rstrip("/") + "/inference"
        self._timeout = timeout_s

    async def transcribe(self, audio: bytes, filename: str, language: str) -> str:
        data = {"response_format": "json", "temperature": "0.0", "language": language}
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                res = await client.post(self._url, files={"file": (filename, audio)}, data=data)
        except httpx.TimeoutException as exc:
            raise SttTimeout("Usługa rozpoznawania mowy przekroczyła czas") from exc
        except httpx.HTTPError as exc:
            raise SttError("Usługa rozpoznawania mowy jest niedostępna") from exc
        if res.status_code != 200:
            raise SttError("Nie udało się rozpoznać mowy")
        try:
            return str(res.json().get("text", "")).strip()
        except ValueError as exc:
            raise SttError("Nieprawidłowa odpowiedź usługi mowy") from exc


class OpenAITranscriber:
    """STT przez endpoint zgodny z OpenAI (`/audio/transcriptions`), np. NIM.

    Adres może być bazą (dopisujemy `/audio/transcriptions`) albo pełnym URL-em.
    Klucz jest opcjonalny — lokalny serwer zwykle go nie wymaga.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str = "",
        model: str = "whisper-1",
        timeout_s: float = 120,
    ) -> None:
        base = endpoint.rstrip("/")
        self._url = base if base.endswith("/audio/transcriptions") else base + "/audio/transcriptions"
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_s

    async def transcribe(self, audio: bytes, filename: str, language: str) -> str:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        data = {"model": self._model, "language": language, "response_format": "json"}
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                res = await client.post(
                    self._url,
                    headers=headers,
                    files={"file": (filename, audio)},
                    data=data,
                )
        except httpx.TimeoutException as exc:
            raise SttTimeout("Usługa rozpoznawania mowy przekroczyła czas") from exc
        except httpx.HTTPError as exc:
            raise SttError("Usługa rozpoznawania mowy jest niedostępna") from exc
        if res.status_code != 200:
            raise SttError("Nie udało się rozpoznać mowy")
        try:
            return str(res.json().get("text", "")).strip()
        except ValueError as exc:
            raise SttError("Nieprawidłowa odpowiedź usługi mowy") from exc
