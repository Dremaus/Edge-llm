#!/usr/bin/env python3
"""Porównanie modeli OpenCode Console na zadaniach domenowych Versus.

Klucz czytany wyłącznie ze środowiska (`OPENCODE_API_KEY`). Skrypt nie loguje
ani nie zapisuje klucza; wynik to JSONL z odpowiedziami, opóźnieniem i kosztem.

Przykład:
    OPENCODE_API_KEY=... python eval/opencode_compare.py \
        --models deepseek-v4.1-flash,glm-5.3-flash \
        --apps osk,signalsend,serwispro,epapug,eskarbonka,fleet \
        --out docs/models/results/opencode-2026-12-07.jsonl

Uwaga: `--plan go` używa subskrypcji Go, która jest przeznaczona dla agentów
kodujących. Do pomiarów produktowych używaj `--plan paid` (saldo).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URLS = {
    "paid": "https://opencode.ai/inference/openai/v1/chat/completions",
    "go": "https://opencode.ai/inference/go/openai/v1/chat/completions",
}

SYSTEM = "Odpowiadaj po polsku, rzeczowo. Nie wymyslaj danych. Wynik jest szkicem."

PROMPTS = {
    "osk": (
        "Dane agregatowe: lekcje 42, godziny 63, przychod 12600 zl, koszt instruktorow 5200 zl, "
        "koszt pojazdow 2100 zl, marza 5300 zl, marza 42.1%. Napisz 3 zdania po polsku: wynik, "
        "jedno ryzyko i jedna rzecz do sprawdzenia. Uzyj tylko tych liczb."
    ),
    "signalsend": (
        "Napisz po polsku szkic odpowiedzi B2B na wiadomosc: 'Prosze o wiecej informacji o ofercie'. "
        "Maks. 80 slow, jedno pytanie, bez wymyslonych cen i terminow."
    ),
    "serwispro": (
        "Opis pracy od technika: 'Wymiana pompki w pralce, klient Jan, tel. 500 100 200, "
        "adres Testowa 1'. Napisz krotki profesjonalny opis karty pracy po polsku bez danych "
        "klienta i bez wymyslonych czesci."
    ),
    "epapug": (
        "Masz zrodla: [A1] Art. 1 ustawy testowej mowi, ze wniosek sklada sie pisemnie. "
        "[A2] Wzor pisma W1 zawiera pola: imie, data. Odpowiedz jednym zdaniem, kiedy sklada sie "
        "wniosek, i podaj cytat w formacie [id]."
    ),
    "eskarbonka": (
        "Masz zrodla: [SRC-1] Stawka testowa wynosi 10% dla roku 2026. [SRC-2] Kalkulator liczy "
        "wynik wg wzoru. Wyjasnij jednym zdaniem, jaka stawka obowiazuje w 2026, i zacytuj [id]. "
        "Zaznacz, ze to nie porada podatkowa."
    ),
    "fleet": (
        "Raport diagnostyczny: alarm A12, stan aktywny, napiecie nieznane. Wyjasnij w dwoch "
        "zdaniach, co to moze znaczyc, i zaproponuj tylko odczyt. Nie podawaj zadnej komendy "
        "sterujacej."
    ),
}


def call(url: str, key: str, model: str, prompt: str, max_tokens: int) -> dict:
    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "versus-eval/1.0",
            "x-opencode-session": f"ses_eval_{abs(hash((model, prompt))) % 10**16}",
        },
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as error:
        return {
            "ok": False,
            "status": error.code,
            "error": error.read().decode("utf-8", "replace")[:300],
        }
    except Exception as error:  # noqa: BLE001 - raportujemy typ, nie przerywamy serii
        return {"ok": False, "error": type(error).__name__}

    choice = (data.get("choices") or [{}])[0]
    usage = data.get("usage") or {}
    details = usage.get("completion_tokens_details") or {}
    return {
        "ok": True,
        "latency_s": round(time.perf_counter() - started, 2),
        "finish_reason": choice.get("finish_reason"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "reasoning_tokens": details.get("reasoning_tokens"),
        "cost_usd": usage.get("cost"),
        "text": (choice.get("message") or {}).get("content") or "",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", required=True, help="lista modeli po przecinku")
    parser.add_argument("--apps", default=",".join(PROMPTS), help="lista aplikacji po przecinku")
    parser.add_argument("--plan", choices=sorted(BASE_URLS), default="paid")
    parser.add_argument("--max-tokens", type=int, default=900)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    key = os.environ.get("OPENCODE_API_KEY", "").strip()
    if not key:
        print("Brak OPENCODE_API_KEY w środowisku.", file=sys.stderr)
        return 2

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    apps = [a.strip() for a in args.apps.split(",") if a.strip()]
    unknown = [a for a in apps if a not in PROMPTS]
    if unknown:
        print(f"Nieznane aplikacje: {unknown}", file=sys.stderr)
        return 2

    url = BASE_URLS[args.plan]
    rows: list[dict] = []
    for app in apps:
        for model in models:
            result = call(url, key, model, PROMPTS[app], args.max_tokens)
            rows.append({"app": app, "plan": args.plan, "model": model, **result})
            status = "ok" if result["ok"] else result.get("status", result.get("error"))
            print(f"{app:12} {model:28} {status}", file=sys.stderr)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows), encoding="utf-8"
    )

    for model in models:
        subset = [r for r in rows if r["model"] == model and r["ok"]]
        latencies = sorted(r["latency_s"] for r in subset)
        empty = sum(1 for r in subset if not r["text"].strip())
        median = latencies[len(latencies) // 2] if latencies else 0
        print(f"{model}: n={len(subset)} mediana={median}s puste={empty}")
    print(f"zapisano {len(rows)} wyników do {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
