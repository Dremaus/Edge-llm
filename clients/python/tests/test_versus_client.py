"""Testy klienta Python: mapowanie błędów, strumień, tryb disabled, maskowanie."""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from versus_client import (
    VersusAuthError,
    VersusClient,
    VersusDisabled,
    VersusForbidden,
    VersusRateLimited,
    VersusUnavailable,
    mask_pii,
)


@contextmanager
def server(mode: str = "ok"):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # cisza w testach
            pass

        def _json(self, status: int, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("content-length", "0") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.headers.get("Authorization") != "Bearer vs_test":
                self._json(401, {"error": "Brak dostępu"})
                return
            if mode == "401":
                self._json(401, {"error": "Brak dostępu"})
            elif mode == "403":
                self._json(403, {"error": "Token usługowy nie ma dostępu"})
            elif mode == "429":
                self._json(429, {"error": "Limit"})
            elif mode == "503":
                self._json(503, {"error": "Niedostępny"})
            elif mode == "stream_error":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'data: {"choices":[{"delta":{"content":"Cz"}}]}\n\n')
                self.wfile.write('data: {"error":"Model padł"}\n\n'.encode())
                self.wfile.write(b"data: [DONE]\n\n")
            elif mode == "stream":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'data: {"choices":[{"delta":{"content":"Cz"}}]}\n\n')
                self.wfile.write(b'data: {"choices":[{"delta":{"content":"esc"}}]}\n\n')
                self.wfile.write(b"data: [DONE]\n\n")
            else:
                self._json(
                    200,
                    {
                        "model": body.get("model", "auto"),
                        "choices": [{"message": {"role": "assistant", "content": "OK"}}],
                        "structured": {"answer": "OK", "citations": ["a1"]},
                    },
                )

        def do_POST_extract(self):
            pass

        def do_POST_extract(self):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def client(base_url: str, **kwargs) -> VersusClient:
    return VersusClient(base_url, token="vs_test", **kwargs)


def test_chat_returns_text_and_structured():
    with server() as base:
        result = client(base).chat([{"role": "user", "content": "hej"}])
    assert result.text == "OK"
    assert result.structured == {"answer": "OK", "citations": ["a1"]}


@pytest.mark.parametrize(
    "mode,error",
    [("401", VersusAuthError), ("403", VersusForbidden), ("429", VersusRateLimited), ("503", VersusUnavailable)],
)
def test_status_codes_map_to_errors(mode, error):
    with server(mode) as base:
        with pytest.raises(error):
            client(base).chat([{"role": "user", "content": "hej"}])


def test_stream_yields_chunks():
    with server("stream") as base:
        chunks = list(client(base).stream([{"role": "user", "content": "hej"}]))
    assert "".join(chunks) == "Czesc"


def test_stream_error_event_raises():
    with server("stream_error") as base:
        with pytest.raises(Exception) as info:
            list(client(base).stream([{"role": "user", "content": "hej"}]))
    assert "Model padł" in str(info.value)


def test_disabled_client_never_calls_network():
    disabled = VersusClient.disabled(app="signalsend")
    assert disabled.enabled is False
    with pytest.raises(VersusDisabled):
        disabled.chat([{"role": "user", "content": "hej"}])


def test_missing_token_disables_client():
    assert VersusClient("http://127.0.0.1:1", token="").enabled is False


def test_mask_pii_matches_server_patterns():
    text = (
        "PESEL 44051401359, NIP 5260250995, REGON 123456785, "
        "IBAN PL61109010140000071219812874, tel. +48 501 234 567, e-mail a@b.pl"
    )
    masked = mask_pii(text)
    for raw in ("44051401359", "5260250995", "123456785", "PL61109010140000071219812874", "501 234 567", "a@b.pl"):
        assert raw not in masked
    for label in ("[PESEL]", "[NIP]", "[REGON]", "[IBAN]", "[TELEFON]", "[E-MAIL]"):
        assert label in masked
