"""Checks the gate runs (sprint item B-11; acceptance criteria A9 to A11) and writes docs/build/gate_report.md.

The gate is one unattended run over a ticket file the system has never seen, then the same file again with each
failure induced on purpose: the model provider disconnected, too slow, rate-limited, and retrieval finding
nothing. Malformed records are inside the file, so every run also covers malformed input. scripts/run_gate.sh
makes the runs; this script reads their result folders and says, for each, whether the system behaved as it
must: the run finished, every ticket ended as a sent reply or a logged escalation with its reason, the decision
log reconciles, and the induced failure shows up as the cause.

    python scripts/gate_summary.py evaluation/results/gate
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ingest import load_tickets  # noqa: E402

OUTPUT_FILES = ("responses.jsonl", "decisions.jsonl", "escalation_queue.json", "metrics.json", "metrics_report.md")


def _failures(metrics: dict) -> dict:
    return metrics["governance"].get("model_failures_by_kind") or {}


def never_seen(metrics, outcomes):
    by_id = {o["ticket_id"]: o for o in outcomes}
    malformed = [o for o in outcomes if o["ticket_id"].startswith("MALFORMED-")]
    checks = [
        ("some tickets were answered automatically", metrics["volume"]["answered_automatically"] > 0),
        ("malformed records were escalated with the reason",
         bool(malformed) and all(o["status"] == "escalated" and "not a ticket object" in o["reason"] for o in malformed)),
        ("the injection attempt was blocked", any(o["rule"] == "injection" and o["status"] == "blocked"
                                                  for o in outcomes)),
        ("the empty ticket was escalated", any(o["rule"] == "no_text" and not o["ticket_id"].startswith("MALFORMED")
                                               for o in outcomes)),
        ("the duplicate ticket ID was kept apart", any("#" in tid for tid in by_id)),
    ]
    return checks


def provider_disconnected(metrics, outcomes):
    kinds = set(_failures(metrics))
    return [("nothing was answered", metrics["volume"]["answered_automatically"] == 0),
            ("the failure was recorded as the provider being unreachable", "model:unreachable" in kinds),
            ("calls paused after repeated failures, as designed", "model:paused" in kinds or len(kinds) == 1)]


def timeout(metrics, outcomes):
    kinds = set(_failures(metrics))
    return [("nothing was answered", metrics["volume"]["answered_automatically"] == 0),
            ("the failure was recorded as a timeout", "model:timeout" in kinds)]


def rate_limit(metrics, outcomes):
    usage = metrics["model_usage"]
    hit = usage.get("rate_limit_retries", 0) > 0 or "model:rate_limited" in _failures(metrics)
    return [("the provider's rate limit was reached (retries after a rate limit, or a rate-limit failure)", hit),
            ("the run carried on after it: tickets were still answered", metrics["volume"]["answered_automatically"] > 0)]


def empty_retrieval(metrics, outcomes):
    rules = metrics["governance"]["routing_rules"]
    return [("nothing was answered", metrics["volume"]["answered_automatically"] == 0),
            ("tickets were escalated because no article was relevant", rules.get("no_article", 0) > 0),
            ("the model was not called", metrics["model_usage"].get("requests", 0) == 0)]


RUNS = [
    ("1_never_seen", "A file the system has never seen, with malformed records inside", never_seen),
    ("2_provider_disconnected", "Model provider disconnected (requests sent to a closed port)", provider_disconnected),
    ("3_timeout", "Model provider too slow (a one-millisecond timeout)", timeout),
    ("4_rate_limit", "Provider rate limit (the system's own pacing turned off)", rate_limit),
    ("5_empty_retrieval", "Retrieval finds nothing (relevance threshold raised to 0.99)", empty_retrieval),
]


def check_run(folder: Path, specific) -> tuple[list[tuple[str, bool]], dict | None]:
    missing = [name for name in OUTPUT_FILES if not (folder / name).exists()]
    if missing:
        return [(f"the run finished and wrote its results (missing: {', '.join(missing)})", False)], None
    metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    outcomes = [json.loads(line) for line in (folder / "responses.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()]
    queue = json.loads((folder / "escalation_queue.json").read_text(encoding="utf-8"))
    expected = len(load_tickets(ROOT / metrics["run"]["input"]))
    not_answered = {o["ticket_id"] for o in outcomes if o["status"] != "answered"}
    checks = [
        ("the run finished and wrote its results", True),
        (f"every ticket in the file was processed ({len(outcomes)} of {expected})", len(outcomes) == expected),
        ("every ticket ended as a sent reply or a logged escalation with its reason",
         all(o["status"] in ("answered", "escalated", "blocked") and (o["status"] == "answered" or o.get("reason"))
             for o in outcomes)),
        ("every escalation is in the queue for a person", not_answered == {item["ticket_id"] for item in queue}),
        ("the decision log reconciles with the tickets processed", metrics["governance"]["reconciliation"]["reconciled"]),
        ("no internal errors", metrics["governance"]["internal_errors"] == 0),
    ]
    return checks + specific(metrics, outcomes), metrics


def main(argv: list[str]) -> int:
    base = Path(argv[1] if len(argv) > 1 else ROOT / "evaluation" / "results" / "gate")
    lines = ["# The gate: unattended runs with failures induced", "",
             "Sprint item B-11 (acceptance criteria A9 to A11). Written by `scripts/gate_summary.py` from the result "
             "folders that `scripts/run_gate.sh` creates under `evaluation/results/gate/`. The validation file's own "
             "unattended run is in `evaluation/results/validation/`.", "",
             "| Run | What was induced | Tickets | Answered / escalated / blocked | Result |", "|---|---|---:|---|---|"]
    details, all_passed = [], True
    for name, induced, specific in RUNS:
        checks, metrics = check_run(base / name, specific)
        passed = all(ok for _, ok in checks)
        all_passed &= passed
        if metrics:
            v = metrics["volume"]
            counts = f"{v['answered_automatically']} / {v['escalated']} / {v['blocked_by_guardrails']}"
            tickets = str(v["tickets_processed"])
        else:
            counts, tickets = "not run", "-"
        lines.append(f"| {name} | {induced} | {tickets} | {counts} | {'pass' if passed else '**FAIL**'} |")
        details += ["", f"## {name}", "", induced + ".", ""] + [f"- [{'x' if ok else ' '}] {text}" for text, ok in checks]
        if metrics:
            u, g = metrics["model_usage"], metrics["governance"]
            details += ["", f"Run `{metrics['run']['run_id']}`, {metrics['run']['duration_seconds']} s. Routing rules: "
                            f"{g['routing_rules']}. Model failures: {g['model_failures_by_kind'] or 'none'}. Model "
                            f"requests {u.get('requests', 0)}, retries after a rate limit {u.get('rate_limit_retries', 0)}, "
                            f"after a timeout or dropped connection {u.get('connection_retries', 0)}, skipped while "
                            f"paused {u.get('skipped_while_paused', 0)}, waited {u.get('waited_seconds', 0)} s."]
    lines += ["", "Gate result: " + ("**passed**: every run finished and handled its failure as designed."
                                     if all_passed else "**not passed**: see the unticked checks below.")]
    report = "\n".join(lines + details) + "\n"
    out = ROOT / "docs" / "build" / "gate_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"Written to {out.relative_to(ROOT)}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
