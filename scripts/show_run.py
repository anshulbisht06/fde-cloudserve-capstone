"""Prints a harness run's results one ticket at a time, readably: what the system decided and why, the reply it
sent or the hand-off a person receives. Used for the video demonstration.

    python -m scripts.show_run evaluation/results/demo
"""
from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

WIDTH = 100


def _wrap(text: str, indent: str = "    ") -> str:
    lines = []
    for paragraph in text.splitlines():
        lines.append(textwrap.fill(paragraph, WIDTH, initial_indent=indent, subsequent_indent=indent) if paragraph
                     else "")
    return "\n".join(lines)


def describe(row: dict) -> str:
    intent = row.get("intent") or {}
    head = (f"{row.get('ticket_id')}  [{row.get('status', '?').upper()}]  {row.get('channel')}, "
            f"{row.get('customer_tier')} plan  |  intent {intent.get('label')} ({intent.get('confidence', 0):.2f})"
            f"  |  rule: {row.get('rule')}")
    parts = [head, _wrap("Why: " + (row.get("reason") or ""))]
    if row.get("status") == "answered":
        checks = row.get("guardrails") or {}
        parts.append(_wrap("Checks: " + ", ".join(f"{name} {result}" for name, result in checks.items())))
        parts.append(_wrap("Reply sent:"))
        parts.append(_wrap(row.get("reply") or "", indent="      "))
    else:
        hand_off = row.get("escalation") or {}
        parts.append(_wrap("Hand-off summary: " + (hand_off.get("summary") or "")))
        found = ", ".join(f"{a['doc_id']} ({a['score']:.2f})" for a in hand_off.get("articles_found") or []) or "none"
        parts.append(_wrap("Articles found: " + found))
        if hand_off.get("unsure_about"):
            parts.append(_wrap("Unsure about: " + "; ".join(hand_off["unsure_about"])))
    return "\n".join(parts)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__.strip())
        return 2
    folder = Path(argv[0])
    rows = [json.loads(line) for line in (folder / "responses.jsonl").read_text().splitlines() if line.strip()]
    for row in rows:
        print(describe(row))
        print("-" * WIDTH)
    counts = {}
    for row in rows:
        counts[row.get("status")] = counts.get(row.get("status"), 0) + 1
    print(f"{len(rows)} tickets: " + ", ".join(f"{n} {status}" for status, n in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
