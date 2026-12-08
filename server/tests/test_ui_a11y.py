"""Statyczny kontrakt dostępności powłoki UI (bez przeglądarki)."""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "app" / "web"


def test_skip_link_is_hidden_and_points_to_composer():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    match = re.search(r"<a\b[^>]*\bid=\"skip-link\"[^>]*>", html)
    assert match is not None
    tag = match.group(0)
    assert 'href="#input"' in tag
    # Ekran parowania nie ma czatu, więc link nie może prowadzić do ukrytego pola.
    assert re.search(r"\bhidden\b", tag)


def test_skip_link_follows_pairing_and_app_state():
    script = (WEB / "app.js").read_text(encoding="utf-8")
    pairing = re.search(r"function showPairing\(\) \{(?P<body>.*?)\n\}", script, re.S)
    app = re.search(r"function showApp\(\) \{(?P<body>.*?)\n\}", script, re.S)
    assert pairing is not None and "els.skip.hidden = true" in pairing.group("body")
    assert app is not None and "els.skip.hidden = false" in app.group("body")
