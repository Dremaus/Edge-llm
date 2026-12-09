"""Lokalny mock modelu i API dla pomiarów wydajności UI Versus.

Nie czyta żadnych prawdziwych plików stanu: token i dane są stałe, a serwer
serwuje wyłącznie `server/app/web`. Uruchomienie:

    python docs/perf/versus-web/mock_server.py server/app/web 8795
"""

from __future__ import annotations

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

WEB_DIR = Path(sys.argv[1]).resolve()
PORT = int(sys.argv[2])
TOKEN = "perf-token"

META = {
    "provider": "mock",
    "models": {
        "auto": "auto",
        "router": "mock/router",
        "main": "mock/main",
        "alt": "mock/alt",
        "vision": "mock/vision",
        "code": "mock/code",
    },
    "code_model_enabled": True,
    "thinking_models": [],
}
SETTINGS = {"language": "pl", "thinking": "off", "chat_model": "qwen"}
READY = {
    "status": "ok",
    "provider": "mock",
    "configured": True,
    "models": {
        "router": META["models"]["router"],
        "main": META["models"]["main"],
        "alt": META["models"]["alt"],
        "vision": META["models"]["vision"],
        "code": META["models"]["code"],
    },
}

LONG_ID = "long"
CONVERSATIONS = {
    "data": [
        {"id": LONG_ID, "title": "Długa historia: 200 wiadomości", "created": 1765000000},
        {"id": "c2", "title": "Testy funkcji dzielącej listę", "created": 1764900000},
        {"id": "c3", "title": "Repo i pliki", "created": 1764800000},
    ]
}

REPOS = [
    {
        "full_name": f"Dremaus/repo-{index:02d}",
        "private": index % 3 != 0,
    }
    for index in range(24)
]
TREE = [
    {
        "name": f"katalog-{index:02d}" if index % 2 else f"plik-{index:02d}.py",
        "type": "dir" if index % 2 else "file",
        "size": 0 if index % 2 else 1200 + index,
        "path": f"katalog-{index:02d}" if index % 2 else f"plik-{index:02d}.py",
    }
    for index in range(48)
]
FILE_TEXT = (
    "# Versus\n\n"
    "To jest testowy plik repozytorium używany wyłącznie do pomiarów UI.\n"
    + "\n".join(f"linia {index}: przykładowa treść pliku." for index in range(1, 120))
    + "\n"
)

STREAM_TEXT = (
    "To jest odpowiedź pomiarowa. " * 30
    + "\n\n**Punkty:**\n"
    + "\n".join(f"- punkt {index} z dłuższym opisem i przykładem." for index in range(1, 61))
    + "\n\n```python\n"
    + "\n".join(
        f"def funkcja_{index}(items):\n    return [item for item in items if item]"
        for index in range(1, 31)
    )
    + "\n```\n\n"
    + "Koniec odpowiedzi pomiarowej. KONIEC_STREAM_9931"
)
STREAM_PIECES = STREAM_TEXT.split(" ")


def _long_messages() -> list[dict]:
    messages: list[dict] = []
    for index in range(200):
        number = index + 1
        if index % 2 == 0:
            content = (
                f"Pytanie {number}: jak zoptymalizować renderowanie długiej historii "
                f"w interfejsie? Opisz krok {number} i podaj przykład."
            )
        else:
            content = (
                f"## Odpowiedź {number}\n\n"
                f"To jest wiadomość numer {number} w długiej historii. "
                "Zawiera akapit, listę i blok kodu, żeby pomiar objął markdown.\n\n"
                "- pierwszy szczegół odpowiedzi,\n"
                "- drugi szczegół z `kodem` w środku,\n"
                "- trzeci szczegół.\n\n"
                "```python\n"
                f"def funkcja_{number}(items):\n"
                "    wynik = []\n"
                "    for item in items:\n"
                "        if item:\n"
                "            wynik.append(item)\n"
                "    return wynik\n"
                "```\n\n"
                f"Podsumowanie wiadomości {number}: zachowaj czytelność i wydajność."
            )
        messages.append(
            {
                "role": "user" if index % 2 == 0 else "assistant",
                "content": content,
                "model": None if index % 2 == 0 else META["models"]["main"],
            }
        )
    return messages


LONG_MESSAGES = _long_messages()
LONG_BYTES = len(json.dumps(LONG_MESSAGES, ensure_ascii=False).encode("utf-8"))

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

PERF_BOOT = """
<script>
(() => {
  const perf = new URLSearchParams(location.search).get('perf') || 'pairing';
  window.__perf = perf;
  if (perf === 'pairing') {
    localStorage.removeItem('versus.token');
    localStorage.removeItem('versus.device');
  } else {
    localStorage.setItem('versus.token', 'perf-token');
    localStorage.setItem('versus.device', 'perf-device');
  }
  localStorage.setItem('versus.theme', 'dark');
  if (perf === 'long' || perf === 'repo') {
    const started = performance.now();
    const timer = setInterval(() => {
      if (perf === 'long') {
        const row = document.querySelector('.conv[data-id="long"]');
        if (row) {
          clearInterval(timer);
          row.click();
        }
      } else {
        const button = document.querySelector('#open-github:not([hidden])');
        if (button) {
          clearInterval(timer);
          button.click();
        }
      }
      if (performance.now() - started > 15000) clearInterval(timer);
    }, 20);
  }
})();
</script>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "VersusPerfMock/1.0"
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
        return self.headers.get("Authorization", "") == f"Bearer {TOKEN}"

    def _index(self) -> bytes:
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        return html.replace(
            '<script type="module" src="./app.js"></script>',
            PERF_BOOT + '<script type="module" src="./app.js"></script>',
        ).encode("utf-8")

    def _static(self) -> None:
        path = urlparse(self.path).path
        entry = STATIC.get(path)
        if entry is None:
            return self._json({"detail": "Not Found"}, 404)
        name, content_type = entry
        body = self._index() if name == "index.html" else (WEB_DIR / name).read_bytes()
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
        if path == "/perf/meta":
            return self._json(
                {
                    "streamWords": len(STREAM_PIECES),
                    "longMessages": len(LONG_MESSAGES),
                    "longBytes": LONG_BYTES,
                }
            )
        if path.startswith("/v1/") and not self._auth():
            return self._json({"detail": "Brak dostępu"}, 401)
        if path == "/v1/meta":
            return self._json(META)
        if path == "/v1/settings":
            return self._json(SETTINGS)
        if path == "/v1/models":
            return self._json({"object": "list", "data": [{"id": "auto", "object": "model"}]})
        if path == "/v1/conversations":
            return self._json(CONVERSATIONS)
        if path == f"/v1/conversations/{LONG_ID}":
            return self._json(
                {
                    "id": LONG_ID,
                    "title": CONVERSATIONS["data"][0]["title"],
                    "messages": LONG_MESSAGES,
                }
            )
        if path.startswith("/v1/conversations/"):
            return self._json({"id": path.rsplit("/", 1)[-1], "title": "Test", "messages": []})
        if path == "/v1/github/status":
            return self._json(
                {"allowed": True, "authenticated": True, "user": "owner", "mode": "token"}
            )
        if path == "/v1/github/repos":
            return self._json({"data": REPOS})
        if path.startswith("/v1/github/repos/") and path.endswith("/tree"):
            return self._json(
                {"owner": "Dremaus", "repo": "repo-00", "path": "", "ref": "", "entries": TREE}
            )
        if path.startswith("/v1/github/repos/") and path.endswith("/file"):
            return self._json(
                {
                    "owner": "Dremaus",
                    "repo": "repo-00",
                    "ref": "",
                    "name": "plik-00.py",
                    "path": "plik-00.py",
                    "text": FILE_TEXT,
                }
            )
        return self._static()

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        if path.startswith("/v1/") and not self._auth():
            return self._json({"detail": "Brak dostępu"}, 401)
        if path == "/v1/pair":
            return self._json({"device_id": "perf-device", "token": TOKEN})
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
        stream = "PERF_STREAM" in content
        pieces = STREAM_PIECES if stream else ["Odpowiedź testowa."]

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("X-Versus-Model", META["models"]["main"])
        self.send_header("X-Versus-Route", "chat")
        self.send_header("X-Versus-Conversation", "c2")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def chunk(payload: object) -> None:
            body = f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
            self.wfile.write(f"{len(body):X}\r\n".encode("ascii") + body + b"\r\n")
            self.wfile.flush()

        for index, piece in enumerate(pieces):
            suffix = "" if index == len(pieces) - 1 else " "
            chunk({"choices": [{"delta": {"content": piece + suffix}}]})
            if stream and index < len(pieces) - 1:
                time.sleep(0.006)
        chunk({"usage": {"prompt_tokens": 820, "completion_tokens": len(pieces), "total_tokens": 820 + len(pieces)}})
        body = b"data: [DONE]\n\n"
        self.wfile.write(f"{len(body):X}\r\n".encode("ascii") + body + b"\r\n")
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()


if __name__ == "__main__":
    print(f"perf mock on http://127.0.0.1:{PORT}, long payload {LONG_BYTES} B", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
