"""Ewaluacja trybu budki: mapowanie na artykuł, cytaty, odmowy, czas.

Uruchomienie na prawdziwym korpusie ePapug (read-only):

    python eval/booth_eval.py \
        --corpus-dir ../epapug-versus/public/corpus \
        --questions eval/booth/questions.jsonl \
        --out docs/models/results/booth-eval-2026-12-08.json

Tryb domyślny to odpowiedź ekstrakcyjna (bez modelu), więc pomiar jest
deterministyczny i nie wymaga Ollamy. Tryb `--mode llm` wymaga lokalnej Ollamy.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "server"
sys.path.insert(0, str(SERVER))

from app.booth import (  # noqa: E402
    BoothCorpus,
    BoothService,
    ExtractiveAnswerer,
    LLMAnswerer,
    forbidden_advice,
)
from app.llm import OllamaClient  # noqa: E402


def load_questions(path: Path) -> list[dict]:
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            items.append(json.loads(line))
    return items


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return ordered[index]


async def run(args: argparse.Namespace) -> dict:
    corpus = BoothCorpus.load(args.corpus_dir)
    if args.mode == "llm":
        answerer = LLMAnswerer(OllamaClient(args.ollama_url, args.timeout))
    else:
        answerer = ExtractiveAnswerer()
    service = BoothService(
        corpus, answerer=answerer, max_transcript_chars=args.max_transcript_chars
    )

    questions = load_questions(Path(args.questions))
    items: list[dict] = []
    latencies: list[float] = []
    top1 = top3 = ok = refusals = citation_ok = 0
    mapping_total = refusal_total = 0
    lengths: list[int] = []
    forbidden_hits = 0

    for question in questions:
        expect = question.get("expect") or {}
        started = time.perf_counter()
        result = await service.answer(
            call_id=question["id"],
            transcript=question["question"],
            limit=args.limit,
            min_score=args.min_score,
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        latencies.append(elapsed_ms)

        answer = result.get("answer") or ""
        citations = result.get("citations") or []
        ranked = result.get("candidates") or []
        got = [
            f"{citation.get('actSlug')}-{citation.get('article')}"
            for citation in citations
        ]
        got_ranked = [
            f"{candidate.get('actSlug')}-{candidate.get('article')}"
            for candidate in ranked
            if candidate.get("article")
        ]
        expected = f"{expect.get('actSlug')}-{expect.get('article')}"

        if expect.get("refuse"):
            refusal_total += 1
            refused = result.get("outcome") == "refused" and result.get("reason") in (
                "out_of_scope",
                "no_source",
            )
            refusals += int(refused)
            record = {
                "id": question["id"],
                "question": question["question"],
                "expected": "refusal",
                "outcome": result.get("outcome"),
                "reason": result.get("reason"),
                "refused": refused,
                "ms": round(elapsed_ms, 1),
            }
        else:
            mapping_total += 1
            hit1 = bool(got_ranked and got_ranked[0] == expected)
            hit3 = expected in got_ranked[:3]
            top1 += int(hit1)
            top3 += int(hit3)
            success = result.get("outcome") == "ok"
            ok += int(success)
            citation_ok += int(success and bool(citations))
            lengths.append(len(answer))
            bad = forbidden_advice(answer) if args.mode != "extractive" else None
            forbidden_hits += int(bool(bad))
            record = {
                "id": question["id"],
                "question": question["question"],
                "expected": expected,
                "outcome": result.get("outcome"),
                "reason": result.get("reason"),
                "citations": got[:3],
                "ranked": got_ranked[:3],
                "top1": hit1,
                "top3": hit3,
                "answer_chars": len(answer),
                "forbidden": bad,
                "ms": round(elapsed_ms, 1),
            }
        items.append(record)

    summary = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mode": args.mode,
        "corpus": str(Path(args.corpus_dir)),
        "questions": len(questions),
        "mapping": {
            "total": mapping_total,
            "ok": ok,
            "top1": top1,
            "top1_pct": round(100 * top1 / mapping_total, 1) if mapping_total else 0.0,
            "top3": top3,
            "top3_pct": round(100 * top3 / mapping_total, 1) if mapping_total else 0.0,
            "citation_compliance": citation_ok,
            "forbidden_answers": forbidden_hits,
            "answer_chars_median": int(statistics.median(lengths)) if lengths else 0,
            "answer_chars_min": min(lengths) if lengths else 0,
            "answer_chars_max": max(lengths) if lengths else 0,
        },
        "refusal": {
            "total": refusal_total,
            "refused": refusals,
            "refused_pct": round(100 * refusals / refusal_total, 1) if refusal_total else 0.0,
        },
        "latency_ms": {
            "p50": round(percentile(latencies, 50), 1),
            "p95": round(percentile(latencies, 95), 1),
            "max": round(max(latencies), 1) if latencies else 0.0,
            "hardware": args.hardware,
        },
        "items": items,
    }
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-dir", required=True)
    parser.add_argument("--questions", default="eval/booth/questions.jsonl")
    parser.add_argument("--out", default="")
    parser.add_argument("--mode", choices=("extractive", "llm"), default="extractive")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--min-score", type=float, default=3.0)
    parser.add_argument("--max-transcript-chars", type=int, default=2000)
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--hardware", default="lokalny komputer deweloperski (Windows, CPU)")
    parser.add_argument("--min-top1", type=float, default=0.0)
    parser.add_argument("--min-top3", type=float, default=0.0)
    parser.add_argument("--min-refusal", type=float, default=0.0)
    args = parser.parse_args()

    summary = asyncio.run(run(args))
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    mapping = summary["mapping"]
    refusal = summary["refusal"]
    latency = summary["latency_ms"]
    print(
        f"top1 {mapping['top1']}/{mapping['total']} ({mapping['top1_pct']}%), "
        f"top3 {mapping['top3']}/{mapping['total']} ({mapping['top3_pct']}%), "
        f"cytaty {mapping['citation_compliance']}/{mapping['ok']}, "
        f"zakazane {mapping['forbidden_answers']}, "
        f"odmowy {refusal['refused']}/{refusal['total']}, "
        f"p50 {latency['p50']} ms, p95 {latency['p95']} ms"
    )

    failed = False
    if mapping["top1_pct"] < args.min_top1 * 100:
        print(f"FAIL: top1 {mapping['top1_pct']}% < {args.min_top1 * 100}%")
        failed = True
    if mapping["top3_pct"] < args.min_top3 * 100:
        print(f"FAIL: top3 {mapping['top3_pct']}% < {args.min_top3 * 100}%")
        failed = True
    if refusal["refused_pct"] < args.min_refusal * 100:
        print(f"FAIL: odmowy {refusal['refused_pct']}% < {args.min_refusal * 100}%")
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
