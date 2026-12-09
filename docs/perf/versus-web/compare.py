"""Porównuje pomiary before/after i wypisuje tabele markdown."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(name: str) -> dict:
    return json.loads((ROOT / "raw" / name).read_text(encoding="utf-8"))


def ms(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value / 1000:.2f} s"


def num(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def kb(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value / 1024:.1f} KB"


def delta(before: float | None, after: float | None, digits: int = 0, suffix: str = "") -> str:
    if before is None or after is None:
        return "—"
    change = after - before
    percent = (change / before * 100) if before else 0
    sign = "+" if change >= 0 else "−"
    return f"{sign}{abs(change):,.{digits}f}{suffix} ({sign}{abs(percent):.0f}%)".replace(",", " ")


def lighthouse_table(before: dict, after: dict, form: str) -> str:
    lines = [
        f"### {form}",
        "",
        "| Stan | Metryka | Przed | Po | Zmiana |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for state, label in (
        ("pairing", "parowanie"),
        ("empty", "czat pusty"),
        ("long", "200 wiadomości"),
        ("repo", "repozytoria"),
    ):
        b = before["summary"][form][state]["median"]
        a = after["summary"][form][state]["median"]
        rows = [
            ("Wynik", f"{b['score']:.0f}", f"{a['score']:.0f}", delta(b["score"], a["score"], 1)),
            ("LCP", ms(b["lcp"]), ms(a["lcp"]), delta(b["lcp"], a["lcp"])),
            ("TBT", f"{num(b['tbt'])} ms", f"{num(a['tbt'])} ms", delta(b["tbt"], a["tbt"])),
            ("CLS", f"{b['cls']:.3f}", f"{a['cls']:.3f}", delta(b["cls"], a["cls"], 3)),
            ("SI", ms(b["si"]), ms(a["si"]), delta(b["si"], a["si"])),
            ("Bajty", kb(b["bytes"]), kb(a["bytes"]), delta(b["bytes"], a["bytes"])),
        ]
        for index, (metric, bv, av, dv) in enumerate(rows):
            name = f"**{label}**" if index == 0 else ""
            lines.append(f"| {name} | {metric} | {bv} | {av} | {dv} |")
    return "\n".join(lines)


def interactions_table(before: dict, after: dict, form: str) -> str:
    b = before["medians"][form]
    a = after["medians"][form]
    rows = [
        ("JS pierwsze wejście (transfer)", kb(b["jsTransfer"]), kb(a["jsTransfer"]), delta(b["jsTransfer"], a["jsTransfer"])),
        ("CSS pierwsze wejście (transfer)", kb(b["cssTransfer"]), kb(a["cssTransfer"]), delta(b["cssTransfer"], a["cssTransfer"])),
        ("Strumień — tokeny/s", num(b["streamTokensPerSecond"], 1), num(a["streamTokensPerSecond"], 1), delta(b["streamTokensPerSecond"], a["streamTokensPerSecond"], 1)),
        ("Strumień — max event (INP proxy)", f"{num(b['streamMaxEvent'])} ms", f"{num(a['streamMaxEvent'])} ms", delta(b["streamMaxEvent"], a["streamMaxEvent"])),
        ("Strumień — long tasks", f"{num(b['streamLongTotal'])} ms", f"{num(a['streamLongTotal'])} ms", delta(b["streamLongTotal"], a["streamLongTotal"])),
        ("Strumień — pełna treść", str(b["streamComplete"]), str(a["streamComplete"]), "—"),
        ("Długa historia — gotowa", f"{num(b['longReadyMs'])} ms", f"{num(a['longReadyMs'])} ms", delta(b["longReadyMs"], a["longReadyMs"])),
        ("Długa historia — DOM", f"{num(b['longNodes'])}", f"{num(a['longNodes'])}", delta(b["longNodes"], a["longNodes"])),
        ("Długa historia — JS heap", kb(b["longHeap"]), kb(a["longHeap"]), delta(b["longHeap"], a["longHeap"])),
        ("Scroll — 62 kroki", f"{num(b['longScrollMs'])} ms", f"{num(a['longScrollMs'])} ms", delta(b["longScrollMs"], a["longScrollMs"])),
        ("Scroll — long tasks", f"{num(b['longScrollLongTotal'])} ms", f"{num(a['longScrollLongTotal'])} ms", delta(b["longScrollLongTotal"], a["longScrollLongTotal"])),
        ("Repo — gotowe", f"{num(b['repoReadyMs'])} ms", f"{num(a['repoReadyMs'])} ms", delta(b["repoReadyMs"], a["repoReadyMs"])),
        ("Repo — DOM", f"{num(b['repoNodes'])}", f"{num(a['repoNodes'])}", delta(b["repoNodes"], a["repoNodes"])),
    ]
    lines = [
        f"### {form}",
        "",
        "| Metryka | Przed | Po | Zmiana |",
        "| --- | ---: | ---: | ---: |",
    ]
    lines.extend(f"| {name} | {bv} | {av} | {dv} |" for name, bv, av, dv in rows)
    return "\n".join(lines)


def main() -> None:
    lb = load("before.json")
    la = load("after.json")
    ib = load("interactions-before.json")
    ia = load("interactions-after.json")
    print("## Lighthouse")
    for form in ("mobile", "desktop"):
        print(lighthouse_table(lb, la, form))
        print()
    print("## Pomiary Playwright")
    for form in ("mobile", "desktop"):
        print(interactions_table(ib, ia, form))
        print()


if __name__ == "__main__":
    main()
