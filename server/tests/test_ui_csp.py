"""CSP interfejsu /versus/: styl wyłącznie z plików, bez inline."""

from __future__ import annotations

from pathlib import Path

from app.main import UI_CSP

WEB = Path(__file__).resolve().parents[1] / "app" / "web"


def test_ui_csp_does_not_need_unsafe_inline_styles():
    assert "style-src 'self'" in UI_CSP
    assert "'unsafe-inline'" not in UI_CSP


def test_web_sources_have_no_inline_style_attributes_or_style_elements():
    # Atrybuty style= w HTML/innerHTML i elementy <style> wymagają unsafe-inline.
    # Przypisania CSSOM (element.style.height = ...) są dozwolone i nie są tu liczone.
    for name in ("index.html", "app.js", "github-access.js", "tutorial/steps.js", "tutorial/tutorial.js"):
        text = (WEB / name).read_text(encoding="utf-8").lower()
        assert "style=" not in text, name
        assert "<style" not in text, name
