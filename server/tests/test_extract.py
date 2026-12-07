from __future__ import annotations

import io

import pytest

from app.extract import ExtractError, extract_text


def test_text_utf8_and_cp1250():
    assert extract_text("notatka.txt", "Zażółć gęślą jaźń".encode()) == "Zażółć gęślą jaźń"
    assert "Zażółć" in extract_text("notatka.txt", "Zażółć gęślą jaźń".encode("cp1250"))


def test_json_and_markdown_are_text():
    assert extract_text("dane.json", b'{"a": 1}') == '{"a": 1}'
    assert extract_text("README.md", b"# Tytul\n\nTresc") == "# Tytul\n\nTresc"


def test_empty_and_unknown_rejected():
    with pytest.raises(ExtractError):
        extract_text("puste.txt", b"")
    with pytest.raises(ExtractError):
        extract_text("puste.txt", b"   \n")
    with pytest.raises(ExtractError):
        extract_text("program.exe", b"MZ")


def test_xlsx_rows_are_extracted():
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Dane"
    ws.append(["imię", "miasto"])
    ws.append(["Ania", "Kraków"])
    buf = io.BytesIO()
    wb.save(buf)
    text = extract_text("dane.xlsx", buf.getvalue())
    assert "# Dane" in text
    assert "Ania\tKraków" in text


def test_pdf_corrupt_is_clean_error():
    with pytest.raises(ExtractError) as error:
        extract_text("zly.pdf", b"%PDF-1.4 not really")
    assert "PDF" in str(error.value)
