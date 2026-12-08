"""Ewaluacja publicznego endpointu web ePapug (anonimowo, bez modelu).

Mierzy te same 30 pytań co budka, ale przez `/v1/web/ask` (JSON, bez streamu),
na prawdziwym korpusie read-only. Tryb ekstrakcyjny jest deterministyczny;
tryb `--mode llm` wymaga lokalnej Ollamy.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

from fastapi.testclient import TestClient  # noqa: E402

from app.booth import BoothCorpus, BoothService, ExtractiveAnswerer, LLMAnswerer  # noqa: E402
from app.config import Settings  # noqa: E402
from app.llm import OllamaClient  # noqa: E402
from app.main import create_app  # noqa: E402
from app.profiles import ProfileStore  # noqa: E402
from app.security.pairing import PairingManager  # noqa: E402
from app.security.tokens import TokenStore  # noqa: E402
from app.storage import Storage  # noqa: E402


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return ordered[index]


def build_client(args: argparse.Namespace, profile_path: Path) -> TestClient:
    answerer = (
        LLMAnswerer(OllamaClient(args.ollama_url, args.timeout))
        if args.mode == "llm"
        else ExtractiveAnswerer()
    )
    service = BoothService(
        BoothCorpus.load(args.corpus_dir),
        answerer=answerer,
        max_transcript_chars=args.max_transcript_chars,
    )
    settings = Settings(
        provider="ollama",
        main_model="bielik",
        router_model="bielik",
        web_origins=args.origin,
        web_rate_per_min=args.rate,
        web_burst=max(1, int(args.rate)),
        web_max_question_chars=args.max_question_chars,
    )
    tokens = TokenStore()
    app = create_app(
        settings,
        None,
        tokens,
        PairingManager(tokens),
        Storage(),
        profiles=ProfileStore(profile_path),
        booth_service=service,
    )
    return TestClient(app)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-dir", required=True)
    parser.add_argument("--questions", default="eval/booth/questions.jsonl")
    parser.add_argument("--out", default="")
    parser.add_argument("--mode", choices=("extractive", "llm"), default="extractive")
    parser.add_argument("--origin", default="https://epapug.example")
    parser.add_argument("--rate", type=float, default=1000.0)
    parser.add_argument("--max-question-chars", type=int, default=500)
    parser.add_argument("--max-transcript-chars", type=int, default=2000)
    parser.add_argument("--min-score", type=float, default=3.0)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--hardware", default="lokalny komputer deweloperski (Windows, CPU)")
    parser.add_argument("--min-top1", type=float, default=0.0)
    parser.add_argument("--min-top3", type=float, default=0.0)
    parser.add_argument("--min-refusal", type=float, default=0.0)
    args = parser.parse_args()

    tmp = ROOT / ".web-eval-profile.json"
    tmp.write_text(
        json.dumps(
            {
                "apps": {
                    "epapug-web": {
                        "name": "ePapug web",
                        "models": ["bielik"],
                        "provider": "local",
                        "scopes": ["web"],
                        "web": True,
                        "booth_limit": args.limit,
                        "booth_min_score": args.min_score,
                        "redact": True,
                        "locale": "pl",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    client = build_client(args, tmp)

    questions = [
        json.loads(line)
        for line in Path(args.questions).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    items: list[dict] = []
    latencies: list[float] = []
    top1 = top3 = ok = refusals = citation_ok = 0
    mapping_total = refusal_total = 0
    lengths: list[int] = []
    forbidden_hits = 0
    started_all = time.perf_counter()

    for question in questions:
        expect = question.get("expect") or {}
        started = time.perf_counter()
        response = client.post(
            "/v1/web/ask",
            headers={"Origin": args.origin, "Content-Type": "application/json"},
            content=json.dumps({"question": question["question"]}).encode("utf-8"),
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        latencies.append(elapsed_ms)
        data = response.json() if response.status_code < 500 else {}
        answer = data.get("answer") or ""
        citations = data.get("citations") or []
        ranked = data.get("candidates") or []
        got_ranked = [
            f"{candidate.get('actSlug')}-{candidate.get('article')}"
            for candidate in ranked
            if candidate.get("article")
        ]
        expected = f"{expect.get('actSlug')}-{expect.get('article')}"

        if expect.get("refuse"):
            refusal_total += 1
            refused = data.get("outcome") == "refused" and data.get("reason") in (
                "out_of_scope",
                "no_source",
            )
            refusals += int(refused)
            record = {
                "id": question["id"],
                "question": question["question"],
                "expected": "refusal",
                "outcome": data.get("outcome"),
                "reason": data.get("reason"),
                "refused": refused,
                "ms": round(elapsed_ms, 1),
            }
        else:
            mapping_total += 1
            hit1 = bool(got_ranked and got_ranked[0] == expected)
            hit3 = expected in got_ranked[:3]
            top1 += int(hit1)
            top3 += int(hit3)
            success = data.get("outcome") == "ok"
            ok += int(success)
            citation_ok += int(success and bool(citations))
            lengths.append(len(answer))
            bad = None
            if args.mode != "extractive":
                from app.booth import forbidden_advice

                bad = forbidden_advice(answer)
            forbidden_hits += int(bool(bad))
            record = {
                "id": question["id"],
                "question": question["question"],
                "expected": expected,
                "outcome": data.get("outcome"),
                "reason": data.get("reason"),
                "ranked": got_ranked[:3],
                "citations": [
                    f"{c.get('actSlug')}-{c.get('article')}" for c in citations[:3]
                ],
                "top1": hit1,
                "top3": hit3,
                "answer_chars": len(answer),
                "forbidden": bad,
                "ms": round(elapsed_ms, 1),
            }
        items.append(record)

    total_s = time.perf_counter() - started_all
    summary = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mode": args.mode,
        "corpus": "epapug public/corpus (read-only)",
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
        "throughput": {
            "requests": len(questions),
            "elapsed_s": round(total_s, 2),
            "rps_sequential": round(len(questions) / total_s, 1) if total_s else 0.0,
            "note": "Pomiar lokalny, jeden proces, tryb ekstrakcyjny; LLM na Acerze będzie wolniejszy.",
        },
        "items": items,
    }
    try:
        tmp.unlink()
    except OSError:
        pass

    text = json.dumps(summary, ensure_ascii=False, indent=2)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    mapping = summary["mapping"]
    refusal = summary["refusal"]
    latency = summary["latency_ms"]
    throughput = summary["throughput"]
    print(
        f"top1 {mapping['top1']}/{mapping['total']} ({mapping['top1_pct']}%), "
        f"top3 {mapping['top3']}/{mapping['total']} ({mapping['top3_pct']}%), "
        f"cytaty {mapping['citation_compliance']}/{mapping['ok']}, "
        f"zakazane {mapping['forbidden_answers']}, "
        f"odmowy {refusal['refused']}/{refusal['total']}, "
        f"p50 {latency['p50']} ms, p95 {latency['p95']} ms, "
        f"{throughput['rps_sequential']} req/s"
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
