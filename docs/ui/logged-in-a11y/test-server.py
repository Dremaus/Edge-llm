"""Minimalny serwer testowy UI Versus (tylko CI/lokalnie, bez sekretĂłw).

Serwuje wyĹ‚Ä…cznie pliki z `server/app/web` i staĹ‚e odpowiedzi API. Token jest
tymczasowy (`test-token`), nie pochodzi z repo ani z environment.
"""

from __future__ import annotations

import json
import mimetypes
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

WEB_DIR = Path(sys.argv[1]).resolve()
PORT = int(sys.argv[2])
OWNER = (sys.argv[3] if len(sys.argv) > 3 else "owner") == "owner"
TOKEN = "test-token"

META = {
    "provider": "nvidia",
    "models": {
        "auto": "auto",
        "router": "nvidia/nemotron-3.5-bolt-e4b",
        "main": "nvidia/nemotron-3-ultra-550b-a55b",
        "alt": "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "vision": "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "code": "poolside/laguna-xs-2.1",
    },
    "code_model_enabled": True,
    "thinking_models": [],
}
SETTINGS = {"language": "pl", "thinking": "off", "chat_model": "qwen"}
READY = {
    "status": "ok",
    "provider": "nvidia",
    "configured": True,
    "models": {
        "router": META["models"]["router"],
        "main": META["models"]["main"],
        "alt": META["models"]["alt"],
        "vision": META["models"]["vision"],
        "code": META["models"]["code"],
    },
}
CONVERSATIONS = {
    "data": [
        {"id": "c1", "title": "Edge computing w piÄ™ciu punktach", "created": 1765000000},
        {"id": "c2", "title": "Testy funkcji dzielÄ…cej listÄ™", "created": 1764900000},
    ]
}
ANSWER = (
    "Edge computing przenosi czÄ™Ĺ›Ä‡ obliczeĹ„ blisko ĹşrĂłdĹ‚a danych. "
    "Zmniejsza opĂłĹşnienie i ogranicza iloĹ›Ä‡ danych wysyĹ‚anych do centrum. "
    "Ma sens tam, gdzie liczy siÄ™ czas reakcji albo praca offline.\n\n"
    "**Kiedy warto:**\n"
    "- urzÄ…dzenia z ograniczonym Ĺ‚Ä…czem,\n"
    "- przetwarzanie obrazu lub dĹşwiÄ™ku na miejscu,\n"
    "- systemy, ktĂłre muszÄ… dziaĹ‚aÄ‡ bez internetu."
)
CODE = (
    "Oto funkcja:\n\n```python\n"
    "def chunks(items, size):\n"
    "    return [items[i:i + size] for i in range(0, len(items), size)]\n"
    "```\n\nTest: `chunks([1, 2, 3], 2)`."
)
REPOS = [
    {"full_name": "Dremaus/Versus", "private": True},
    {"full_name": "Dremaus/epapug", "private": True},
]
TREE = [
    {"name": "README.md", "type": "file", "size": 1200},
    {"name": "server", "type": "dir"},
]
FILE_TEXT = "# Versus\n\nTestowy plik repozytorium dla zrzutu.\n" * 12

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/github-access.js": ("github-access.js", "text/javascript; charset=utf-8"),
    "/tutorial/steps.js": ("tutorial/steps.js", "text/javascript; charset=utf-8"),
    "/tutorial/tutorial.js": ("tutorial/tutorial.js", "text/javascript; charset=utf-8"),
    "/tutorial/tutorial.css": ("tutorial/tutorial.css", "text/css; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "VersusUITest/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, _fmt: str, *_args: object) -> None:
        return

    def _json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _auth(self) -> bool:
        header = self.headers.get("Authorization", "")
        return header == f"Bearer {TOKEN}"

    def _static(self) -> None:
        path = urlparse(self.path).path
        entry = STATIC.get(path)
        if entry is None:
            self._json({"detail": "Not Found"}, 404)
            return
        name, content_type = entry
        body = (WEB_DIR / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/ready":
            return self._json(READY)
        if path == "/v1/booth/health":
            return self._json({"status": "ok", "service": "booth"})
        if path.startswith("/v1/") and not self._auth():
            return self._json({"detail": "Brak dostÄ™pu"}, 401)
        if path == "/v1/meta":
            return self._json(META)
        if path == "/v1/settings":
            return self._json(SETTINGS)
        if path == "/v1/models":
            return self._json({"object": "list", "data": [{"id": "auto", "object": "model"}]})
        if path == "/v1/conversations":
            return self._json(CONVERSATIONS)
        if path.startswith("/v1/conversations/"):
            return self._json({"id": "c1", "title": CONVERSATIONS["data"][0]["title"], "messages": []})
        if path.startswith("/v1/github/") and not OWNER:
            return self._json({"error": "Repozytoria sÄ… dostÄ™pne tylko dla wĹ‚aĹ›ciciela", "code": "repos_forbidden"}, 403)
        if path == "/v1/github/status":
            return self._json({"allowed": True, "authenticated": True, "user": "owner", "mode": "token"})
        if path == "/v1/github/repos":
            return self._json({"data": REPOS})
        if path.startswith("/v1/github/repos/") and path.endswith("/tree"):
            return self._json({"owner": "Dremaus", "repo": "Versus", "path": "", "ref": "", "entries": TREE})
        if path.startswith("/v1/github/repos/") and path.endswith("/file"):
            return self._json({"owner": "Dremaus", "repo": "Versus", "ref": "", "name": "README.md", "text": FILE_TEXT})
        return self._static()

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        if path.startswith("/v1/") and not self._auth():
            return self._json({"detail": "Brak dostÄ™pu"}, 401)
        if path == "/v1/pair":
            return self._json({"device_id": "dev-a11y", "token": TOKEN})
        if path != "/v1/chat/completions":
            return self._json({"detail": "Not Found"}, 404)
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = {}
        content = ""
        for message in reversed(data.get("messages") or []):
            if message.get("role") == "user":
                value = message.get("content")
                content = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                break
        if "429" in content or "limit" in content.lower():
            time.sleep(0.5)
            return self._json({"error": "Limit zapytaĹ„. SprĂłbuj pĂłĹşniej.", "code": "rate_limited"}, 429)
        text = CODE if ("kod" in content.lower() or "python" in content.lower()) else ANSWER
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("X-Versus-Model", META["models"]["main"])
        self.send_header("X-Versus-Route", "chat")
        self.send_header("X-Versus-Conversation", "c1")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def chunk(payload: object) -> None:
            body = f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
            self.wfile.write(f"{len(body):X}\r\n".encode("ascii") + body + b"\r\n")
            self.wfile.flush()

        pieces = [text[index:index + 24] for index in range(0, len(text), 24)]
        for index, piece in enumerate(pieces):
            chunk({"choices": [{"delta": {"content": piece}}]})
            if index < len(pieces) - 1:
                time.sleep(0.08)
        chunk({"usage": {"prompt_tokens": 820, "completion_tokens": 210, "total_tokens": 1030}})
        body = b"data: [DONE]\n\n"
        self.wfile.write(f"{len(body):X}\r\n".encode("ascii") + body + b"\r\n")
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()


ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


