#!/usr/bin/env python3
"""Cohen's kappa dla dwóch arkuszy ocen 0/1/2.

Usage:
    python tools/kappa.py grader2-sheet-rater1.csv grader2-sheet-rater2.csv [--json]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

COLUMN = "score_0_1_2"
VALID = {"0", "1", "2"}


def load(path: Path) -> dict[str, int]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "blind_id" not in reader.fieldnames or COLUMN not in reader.fieldnames:
            raise ValueError(f"{path}: wymagane kolumny blind_id i {COLUMN}")
        scores: dict[str, int] = {}
        for row in reader:
            blind = (row.get("blind_id") or "").strip()
            value = (row.get(COLUMN) or "").strip()
            if not blind:
                continue
            if value not in VALID:
                raise ValueError(f"{path}: {blind}: ocena musi być 0, 1 albo 2 (jest {value!r})")
            scores[blind] = int(value)
    return scores


def cohen_kappa(first: list[int], second: list[int]) -> tuple[float, float, float]:
    n = len(first)
    if n == 0:
        raise ValueError("brak wspólnych pozycji")
    observed = sum(a == b for a, b in zip(first, second)) / n
    categories = sorted({*first, *second})
    expected = sum(
        (first.count(category) / n) * (second.count(category) / n) for category in categories
    )
    if expected == 1.0:
        return 1.0, observed, expected
    return (observed - expected) / (1.0 - expected), observed, expected


def interpretation(value: float) -> str:
    if value < 0.40:
        return "słaba"
    if value < 0.60:
        return "umiarkowana"
    if value < 0.80:
        return "dobra"
    return "bardzo dobra"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        first = load(args.first)
        second = load(args.second)
    except (OSError, ValueError) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 2

    ids = sorted(set(first) & set(second))
    missing = sorted(set(first) ^ set(second))
    if missing:
        print(f"Błąd: brak wspólnych ocen dla: {', '.join(missing[:10])}", file=sys.stderr)
        return 2

    a = [first[i] for i in ids]
    b = [second[i] for i in ids]
    kappa, observed, expected = cohen_kappa(a, b)
    matrix = {(x, y): sum(1 for i, j in zip(a, b) if i == x and j == y) for x in (0, 1, 2) for y in (0, 1, 2)}

    payload = {
        "n": len(ids),
        "observed_agreement": round(observed, 4),
        "expected_agreement": round(expected, 4),
        "kappa": round(kappa, 4),
        "interpretation": interpretation(kappa),
        "matrix": {f"{x},{y}": count for (x, y), count in matrix.items()},
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"n = {len(ids)}")
    print(f"zgodność obserwowana = {observed:.3f}")
    print(f"zgodność oczekiwana   = {expected:.3f}")
    print(f"Cohen kappa           = {kappa:.3f} ({interpretation(kappa)})")
    print("macierz (rater1, rater2):")
    for x in (0, 1, 2):
        print("  " + "  ".join(f"{x},{y}:{matrix[(x, y)]}" for y in (0, 1, 2)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
