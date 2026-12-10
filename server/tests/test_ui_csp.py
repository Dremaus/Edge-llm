"""CSP interfejsu /versus/: styl wyłącznie z plików, bez inline."""

from __future__ import annotations

from pathlib import Path

from app.main import DEMO_CHAT_CSP, DEMO_CSP, UI_CSP

WEB = Path(__file__).resolve().parents[1] / "app" / "web"
PUBLIC_DEMO_WEB = Path(__file__).resolve().parents[1] / "app" / "public_demo_web"


def test_ui_csp_does_not_need_unsafe_inline_styles():
    assert "style-src 'self'" in UI_CSP
    assert "'unsafe-inline'" not in UI_CSP


def test_static_demo_csp_blocks_all_network_connections():
    assert "script-src 'self'" in DEMO_CSP
    assert "style-src 'self'" in DEMO_CSP
    assert "connect-src 'none'" in DEMO_CSP
    assert "'unsafe-inline'" not in DEMO_CSP


def test_interactive_demo_csp_allows_only_self_connections():
    assert "script-src 'self'" in DEMO_CHAT_CSP
    assert "style-src 'self'" in DEMO_CHAT_CSP
    assert "connect-src 'self'" in DEMO_CHAT_CSP
    assert "connect-src 'none'" not in DEMO_CHAT_CSP
    assert "'unsafe-inline'" not in DEMO_CHAT_CSP


def test_web_sources_have_no_inline_style_attributes_or_style_elements():
    # Atrybuty style= w HTML/innerHTML i elementy <style> wymagają unsafe-inline.
    # Przypisania CSSOM (element.style.height = ...) są dozwolone i nie są tu liczone.
    for name in (
        "index.html",
        "app.js",
        "github-access.js",
        "tutorial/steps.js",
        "tutorial/tutorial.js",
        "demo/index.html",
        "demo/demo.js",
    ):
        text = (WEB / name).read_text(encoding="utf-8").lower()
        assert "style=" not in text, name
        assert "<style" not in text, name
    for name in ("index.html", "app.js"):
        text = (PUBLIC_DEMO_WEB / name).read_text(encoding="utf-8").lower()
        assert "style=" not in text, name
        assert "<style" not in text, name
