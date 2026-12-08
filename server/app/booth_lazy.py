"""Leniwe ładowanie korpusu budki: /ready nie czeka na indeks."""

from __future__ import annotations

import logging
import threading

from .answer_service import build_answer_service
from .booth import BoothCorpus, BoothError, BoothService
from .config import Settings
from .profiles import AppProfile

log = logging.getLogger("edge.booth")


class LazyBoothCorpus:
    """Ładuje korpus raz, w tle albo przy pierwszym zapytaniu, pod blokadą."""

    def __init__(
        self,
        corpus_dir: str,
        settings: Settings,
        booth_profile: AppProfile | None,
        web_profile: AppProfile | None,
    ) -> None:
        self._corpus_dir = corpus_dir
        self._settings = settings
        self._booth_profile = booth_profile
        self._web_profile = web_profile
        self._lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._started = False
        self._state = "loading"
        self._error: BoothError | None = None
        self._booth: BoothService | None = None
        self._web: BoothService | None = None

    @property
    def state(self) -> str:
        return self._state

    @property
    def has_booth(self) -> bool:
        return self._booth_profile is not None

    @property
    def has_web(self) -> bool:
        return self._web_profile is not None

    def start(self) -> None:
        """Startuje ładowanie w tle; pierwsze zapytanie i tak poczeka na lock."""
        if self._started:
            return
        with self._start_lock:
            if self._started:
                return
            self._started = True
        threading.Thread(
            target=self.load,
            daemon=True,
            name="versus-corpus-load",
        ).start()

    def load(self) -> None:
        if self._state == "ready":
            return
        with self._lock:
            if self._state == "ready":
                return
            if self._state == "error":
                return
            try:
                corpus = BoothCorpus.load(self._corpus_dir)
                booth = (
                    build_answer_service(self._booth_profile, corpus, self._settings)
                    if self._booth_profile is not None
                    else None
                )
                web = (
                    build_answer_service(self._web_profile, corpus, self._settings)
                    if self._web_profile is not None
                    else None
                )
            except BoothError as exc:
                # Bez ścieżek i treści w logu/health — tylko kod kontraktu.
                self._error = exc
                self._state = "error"
                log.warning("booth corpus load failed code=%s", exc.code)
                return
            except Exception as exc:  # noqa: BLE001 - stan ma być raportowany, nie wywalać startu
                self._error = BoothError(
                    "corpus_unavailable", "Nie można wczytać korpusu", 503
                )
                self._state = "error"
                log.error("booth corpus load failed type=%s", type(exc).__name__)
                return
            self._booth = booth
            self._web = web
            self._state = "ready"
            log.info("booth corpus ready segments=%d", len(corpus))

    def booth_service(self) -> BoothService:
        self.load()
        if self._state == "error":
            raise self._error or BoothError(
                "corpus_unavailable", "Korpus jest niedostępny", 503
            )
        if self._booth is None:
            raise BoothError(
                "booth_unavailable", "Tryb budki nie jest skonfigurowany", 503
            )
        return self._booth

    def web_service(self) -> BoothService:
        self.load()
        if self._state == "error":
            # Kontrakt web bez korpusu to web_unavailable, nie szczegóły loadera.
            raise BoothError("web_unavailable", "Strona nie jest skonfigurowana", 503)
        if self._web is None:
            raise BoothError("web_unavailable", "Strona nie jest skonfigurowana", 503)
        return self._web


class LazyBoothService:
    """Cienki adapter, żeby endpointy widziały `.answer()` jak w BoothService."""

    def __init__(self, corpus: LazyBoothCorpus, kind: str) -> None:
        self._corpus = corpus
        self._kind = kind

    async def answer(self, **kwargs):
        service = (
            self._corpus.booth_service()
            if self._kind == "booth"
            else self._corpus.web_service()
        )
        return await service.answer(**kwargs)
