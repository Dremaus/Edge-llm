"""Sprawdza wynik docs/ui/logged-in-a11y/run.js; exit 1 przy problemie."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "qa-report.json"


def main() -> int:
    if not REPORT.is_file():
        print(f"FAIL: brak {REPORT}")
        return 1
    data = json.loads(REPORT.read_text(encoding="utf-8"))
    problems: list[str] = []

    if data.get("errors"):
        problems.append(f"console/page errors: {data['errors'][:5]}")

    axe_bad = {key: value for key, value in data.get("axe", {}).items() if value}
    if axe_bad:
        problems.append(f"axe: {axe_bad}")

    layout_bad = {
        key: value
        for key, value in data.get("layout", {}).items()
        if value.get("overflow") or value.get("smallTargets")
    }
    if layout_bad:
        problems.append(f"layout: {layout_bad}")

    a11y = data.get("a11y", {})
    conversation = a11y.get("conversation", {})
    escape = a11y.get("escape", {})
    checks = {
        "focusAfterSend": conversation.get("focusAfterSend") == "stop",
        "focusAfterDone": conversation.get("focusAfterDone") == "input",
        "liveMutations": 2 <= int(conversation.get("liveMutations", 0)) <= 5,
        "liveChars": int(conversation.get("liveChars", 0)) > 0,
        "copyLabel": conversation.get("copyLabel") == "Kopiuj odpowiedź",
        "escapeStop": escape.get("stopHidden") is True,
        "escapeSend": escape.get("sendDisabled") is False,
        "escapeLive": "Zatrzymano" in str(escape.get("live", "")),
        "retryFocus": a11y.get("retryFocus") == "stop",
        "codeCopyLabel": str(a11y.get("codeCopyLabel", "")).startswith("Kopiuj kod"),
    }
    failed_checks = [name for name, ok in checks.items() if not ok]
    if failed_checks:
        problems.append(f"a11y checks: {failed_checks}")

    if len(data.get("screenshots", [])) < 20:
        problems.append(f"zbyt mało zrzutów: {len(data.get('screenshots', []))}")

    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print("PASS: a11y, axe, layout i funkcje strumienia")
    return 0


if __name__ == "__main__":
    sys.exit(main())
