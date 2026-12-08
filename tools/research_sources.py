#!/usr/bin/env python3
"""Zbiera partię źródeł do docs/models/SOURCES.csv.

Tylko publiczne metadane: arXiv API i wskazane strony dokumentacji. Każdy URL jest
sprawdzany żądaniem HTTP (200/202). Deduplikacja po URL. Nie zapisuje treści stron.

Użycie:
    python tools/research_sources.py --batch 1 --count 100
"""

from __future__ import annotations

import argparse
import csv
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "docs" / "models" / "SOURCES.csv"
SUMMARY_DIR = ROOT / "docs" / "models"
ATOM = "{http://www.w3.org/2005/Atom}"
UA = "versus-research/1.0 (source registry)"

QUERIES = [
    ('all:"prompt injection" AND all:"large language model"', "injection"),
    ('all:"LLM-as-a-judge"', "sedzia"),
    ('all:"hallucination" AND all:"large language model"', "halucynacje"),
    ('all:"retrieval-augmented generation" AND all:"citation"', "cytowanie"),
    ('all:"structured output" AND all:"language model"', "json"),
    ('all:"quantization" AND all:"large language model"', "kwantyzacja"),
    ('all:"multilingual" AND all:"evaluation" AND all:"language model"', "wielojezycznosc"),
    ('all:"Polish" AND all:"language model"', "polski"),
    ('all:"safety alignment" AND all:"language model"', "bezpieczenstwo"),
    ('all:"model routing" AND all:"LLM"', "routing"),
]

OFFICIAL = [
    ("https://docs.nvidia.com/nim/index.html", "NVIDIA NIM", "dokumentacja",
     "NVIDIA NIM to zestaw mikroserwisow do hostowania modeli z API zgodnym z OpenAI."),
    ("https://docs.nvidia.com/nim/large-language-models/latest/api-reference.html", "NVIDIA NIM API reference", "dokumentacja-api",
     "Referencja API NIM opisuje endpointy chat/completions i obsluge bledow."),
    ("https://docs.vllm.ai/en/latest/", "vLLM documentation", "dokumentacja",
     "vLLM opisuje serwer OpenAI-compatible i mechanizm PagedAttention."),
    ("https://docs.nvidia.com/tensorrt-llm/index.html", "TensorRT-LLM documentation", "dokumentacja",
     "TensorRT-LLM opisuje optymalizacje inferencji na GPU NVIDIA."),
    ("https://genai.owasp.org/llm-top-10/", "OWASP Top 10 for LLM Applications", "standard",
     "OWASP wyroznil prompt injection jako LLM01, pierwsze ryzyko aplikacji LLM."),
    ("https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html", "OWASP LLM Prompt Injection Prevention", "standard",
     "OWASP opisuje ograniczanie prompt injection: traktowanie danych jako niezaufanych i kontrole wyjscia."),
    ("https://www.nist.gov/itl/ai-risk-management-framework", "NIST AI Risk Management Framework", "standard",
     "NIST AI RMF definiuje zarzadzanie ryzykiem systemow AI: mapowanie, pomiar, zarzadzanie."),
    ("https://eur-lex.europa.eu/eli/reg/2024/1689/oj", "EU AI Act (Regulation 2024/1689)", "regulamin",
     "AI Act ustanawia obowiazki dla systemow AI wedlug poziomu ryzyka."),
    ("https://eur-lex.europa.eu/eli/reg/2016/679/oj", "GDPR (Regulation 2016/679)", "regulamin",
     "RODO okresla zasady przetwarzania danych osobowych w UE."),
    ("https://fastapi.tiangolo.com/tutorial/security/", "FastAPI Security", "dokumentacja",
     "FastAPI opisuje dependency injection dla tokenow i OAuth2."),
    ("https://json-schema.org/specification", "JSON Schema specification", "standard",
     "JSON Schema definiuje walidacje struktury JSON."),
    ("https://spec.openapis.org/oas/v3.1.0.html", "OpenAPI Specification 3.1.0", "standard",
     "OpenAPI 3.1 opisuje kontrakt HTTP API i walidacje schematow."),
    ("https://docs.pydantic.dev/latest/", "Pydantic documentation", "dokumentacja",
     "Pydantic opisuje walidacje danych i modele w Pythonie."),
    ("https://www.python-httpx.org/", "HTTPX documentation", "dokumentacja",
     "HTTPX opisuje asynchroniczny klient HTTP z timeoutami."),
    ("https://docs.pytest.org/en/stable/", "pytest documentation", "dokumentacja",
     "pytest opisuje fixtures, parametryzacje i asercje."),
    ("https://docs.astral.sh/ruff/", "Ruff documentation", "dokumentacja",
     "Ruff opisuje linting i formatowanie kodu Python."),
    ("https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions", "GitHub Actions security hardening", "dokumentacja",
     "GitHub opisuje utwardzanie workflow: minimalne uprawnienia i pinowanie akcji."),
    ("https://developer.mozilla.org/en-US/docs/Web/HTTP/CSP", "MDN Content Security Policy", "dokumentacja",
     "MDN opisuje CSP i ograniczanie zrodel skryptow."),
    ("https://www.w3.org/WAI/WCAG22/quickref/", "WCAG 2.2 Quick Reference", "standard",
     "WCAG 2.2 definiuje kryteria dostepnosci, m.in. kontrast i rozmiar celow."),
    ("https://developer.chrome.com/docs/lighthouse/overview", "Lighthouse overview", "dokumentacja",
     "Lighthouse mierzy wydajnosc, dostepnosc i SEO stron."),
    ("https://owasp.org/www-project-top-ten/", "OWASP Top 10", "standard",
     "OWASP Top 10 opisuje najwazniejsze klasy ryzyk aplikacji webowych."),
]


def fetch(url: str, timeout: float = 20.0) -> int:
    request = urllib.request.Request(url, headers={"User-Agent": UA}, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read(1024)
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except Exception:
        return 0


def first_sentence(text: str, limit: int = 240) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    match = re.match(r"(.{20,}?[.!?])(?:\s|$)", clean)
    sentence = match.group(1) if match else clean
    return sentence[:limit]


def arxiv(topic_query: str, label: str, limit: int = 8, offset: int = 0) -> list[dict[str, str]]:
    params = urllib.parse.urlencode({
        "search_query": topic_query,
        "start": offset,
        "max_results": limit,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    })
    request = urllib.request.Request(f"http://export.arxiv.org/api/query?{params}", headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=40) as response:
        root = ET.fromstring(response.read())
    rows = []
    for entry in root.findall(f"{ATOM}entry"):
        link = entry.find(f"{ATOM}id")
        title = entry.find(f"{ATOM}title")
        published = entry.find(f"{ATOM}published")
        summary = entry.find(f"{ATOM}summary")
        if link is None or title is None:
            continue
        url = (link.text or "").strip()
        if not url:
            continue
        rows.append({
            "url": url.replace("http://", "https://", 1),
            "title": re.sub(r"\s+", " ", title.text or "").strip(),
            "date": (published.text or "")[:10],
            "type": "preprint",
            "claim": "Abstrakt: " + first_sentence(summary.text if summary is not None else ""),
            "credibility": "B",
            "topic": label,
        })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--per-query", type=int, default=8)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()

    existing = list(csv.DictReader(CSV_PATH.open(encoding="utf-8")))
    known = {row["url"].rstrip("/") for row in existing}
    candidates: list[dict[str, str]] = []
    for url, title, kind, claim in OFFICIAL:
        candidates.append({
            "url": url, "title": title, "date": date.today().isoformat(),
            "type": kind, "claim": claim, "credibility": "A", "topic": "dokumentacja",
        })
    for query, label in QUERIES:
        try:
            candidates.extend(arxiv(query, label, args.per_query, args.offset))
            time.sleep(3)
        except Exception as error:  # noqa: BLE001 - raportujemy temat, nie przerywamy partii
            print(f"arXiv failed: {label}: {type(error).__name__}")

    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    duplicates = 0
    for row in candidates:
        key = row["url"].rstrip("/")
        if key in known or key in seen:
            duplicates += 1
            continue
        seen.add(key)
        unique.append(row)

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda row: fetch(row["url"]), unique))

    accepted: list[dict[str, str]] = []
    rejected: list[tuple[str, int]] = []
    for row, status in zip(unique, statuses):
        if status in (200, 202):
            accepted.append(row)
        else:
            rejected.append((row["url"], status))
        if len(accepted) >= args.count:
            break

    with CSV_PATH.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        for row in accepted:
            writer.writerow([
                row["url"], row["title"], row["date"], row["type"], row["claim"],
                row["credibility"],
            ])

    by_topic: dict[str, int] = {}
    for row in accepted:
        by_topic[row["topic"]] = by_topic.get(row["topic"], 0) + 1
    summary = [
        f"# Partia {args.batch} źródeł",
        "",
        f"Data: {date.today().isoformat()}",
        f"Dodane: **{len(accepted)}**; duplikaty pominięte: {duplicates}; odrzucone (HTTP): {len(rejected)}.",
        f"Razem w rejestrze: **{len(existing) + len(accepted)}**.",
        "",
        "| Temat | Dodane |",
        "| --- | ---: |",
        *[f"| {topic} | {count} |" for topic, count in sorted(by_topic.items())],
        "",
        "Każdy wpis ma URL, tytuł, datę, typ, twierdzenie i wiarygodność. Preprinty mają B;",
        "twierdzenia z jednego źródła pozostają niepotwierdzone do czasu drugiego źródła.",
    ]
    if rejected:
        summary += ["", "## Odrzucone", "", *[f"- {url} → HTTP {status}" for url, status in rejected[:20]]]
    path = SUMMARY_DIR / f"SOURCES-BATCH-{args.batch:02d}.md"
    path.write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"added {len(accepted)}, dup {duplicates}, rejected {len(rejected)}, total {len(existing)+len(accepted)}")
    print(f"summary {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
