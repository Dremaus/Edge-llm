"""Ekstrakcja tekstu z dokumentów użytkownika (bez zapisu na dysk).

Endpoint `/v1/extract` przyjmuje surowe bajty i zwraca tekst do wklejenia w czat.
Obsługiwane: txt, md, csv, json, log, pdf, xlsx. Wszystkie limity są twarde:
rozmiar sprawdza middleware, liczbę stron/wierszy i znaków ten moduł.
"""

from __future__ import annotations

import io
from pathlib import Path

MAX_CHARS = 60_000
MAX_PDF_PAGES = 40
MAX_SHEET_ROWS = 2_000
MAX_SHEET_COLS = 50
TEXT_EXT = {".txt", ".md", ".csv", ".json", ".log", ".tsv"}
DOC_EXT = {".pdf", ".xlsx", ".xlsm"}


class ExtractError(ValueError):
    pass


def extract_text(name: str, data: bytes) -> str:
    if not data:
        raise ExtractError("Plik jest pusty.")
    suffix = Path(name).suffix.lower()
    if suffix in TEXT_EXT:
        text = _decode_text(data)
    elif suffix == ".pdf":
        text = _read_pdf(data)
    elif suffix in {".xlsx", ".xlsm"}:
        text = _read_xlsx(data)
    else:
        raise ExtractError("Obsługiwane pliki: txt, md, csv, json, log, pdf, xlsx.")
    text = text.replace("\x00", " ").strip()
    if not text:
        raise ExtractError("Nie znaleziono tekstu w pliku.")
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rstrip() + "\n\n[tekst skrócony do limitu]"
    return text


def _decode_text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1250", errors="replace")


def _read_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - zależność opcjonalna
        raise ExtractError("Obsługa PDF jest niedostępna.") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractError("PDF jest zaszyfrowany.")
        pages = reader.pages[:MAX_PDF_PAGES]
        parts = []
        for page in pages:
            parts.append(page.extract_text() or "")
        return "\n".join(parts)
    except ExtractError:
        raise
    except Exception as exc:
        raise ExtractError("Nie udało się odczytać PDF.") from exc


def _read_xlsx(data: bytes) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - zależność opcjonalna
        raise ExtractError("Obsługa XLSX jest niedostępna.") from exc
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ExtractError("Nie udało się odczytać arkusza.") from exc
    try:
        lines: list[str] = []
        for sheet in workbook.worksheets:
            lines.append(f"# {sheet.title}")
            for row_index, row in enumerate(sheet.iter_rows(values_only=True)):
                if row_index >= MAX_SHEET_ROWS:
                    lines.append("[arkusz skrócony]")
                    break
                cells = ["" if cell is None else str(cell) for cell in row[:MAX_SHEET_COLS]]
                if any(cells):
                    lines.append("\t".join(cells).rstrip())
            if any(line.startswith("[arkusz") for line in lines[-1:]):
                break
        return "\n".join(lines)
    finally:
        workbook.close()
