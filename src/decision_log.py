"""The decision log (FR-10, NFR-05; acceptance criterion A8).

Every decision the pipeline takes is written here, one record per stage, with the fields the governance
framework asks for: what was decided, how confidently, from which sources, against which threshold, which
guardrails passed, under which prompt version and which requirement. Records go to a SQLite database (one
per run, in the run's output folder) and are exported to JSON Lines for reading.

Stages follow the governance framework: classification records the intent and urgency and hands on
("proceed"); routing records auto_respond or escalate, with the retrieved articles in sources_used; generation
records the draft ("proceed") or a decline ("escalate"); validation records auto_respond (sent) or block. A
ticket's outcome is always its last record that is not "proceed".
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

STAGES = ("classification", "routing", "generation", "validation")
ACTIONS = ("proceed", "auto_respond", "escalate", "block")
FIELDS = ("decision_id", "run_id", "timestamp", "ticket_id", "stage", "input_summary", "model",
          "prediction", "alternatives", "sources_used", "threshold_applied", "action_taken", "reason",
          "guardrail_results", "prompt_version", "requirement_ids", "details")
_JSON_FIELDS = {"model", "prediction", "alternatives", "sources_used", "guardrail_results", "requirement_ids",
                "details"}


def summarise_input(text: str, limit: int = 160) -> str:
    """The start of the ticket text on one line: enough to recognise it in the log."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


class DecisionLog:
    def __init__(self, path: str | Path, run_id: str | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id or datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%SZ")
        self._db = sqlite3.connect(str(self.path))
        columns = ", ".join(f"{f} TEXT" if f != "threshold_applied" else f"{f} REAL" for f in FIELDS)
        self._db.execute(f"CREATE TABLE IF NOT EXISTS decisions ({columns}, PRIMARY KEY (decision_id))")
        self._db.commit()

    def record(self, *, ticket_id: str, stage: str, action_taken: str, reason: str, input_summary: str = "",
               model: dict | None = None, prediction: dict | None = None, alternatives: list | None = None,
               sources_used: list | None = None, threshold_applied: float | None = None,
               guardrail_results: dict | None = None, prompt_version: str | None = None,
               requirement_ids: list[str] | None = None, details: dict | None = None) -> dict:
        if stage not in STAGES:
            raise ValueError(f"unknown stage {stage!r}")
        if action_taken not in ACTIONS:
            raise ValueError(f"unknown action {action_taken!r}")
        entry = {
            "decision_id": uuid.uuid4().hex, "run_id": self.run_id,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "ticket_id": ticket_id, "stage": stage, "input_summary": input_summary,
            "model": model or {}, "prediction": prediction or {}, "alternatives": alternatives or [],
            "sources_used": sources_used or [], "threshold_applied": threshold_applied,
            "action_taken": action_taken, "reason": reason, "guardrail_results": guardrail_results or {},
            "prompt_version": prompt_version, "requirement_ids": requirement_ids or [], "details": details or {},
        }
        self._db.execute(f"INSERT INTO decisions ({', '.join(FIELDS)}) VALUES ({', '.join('?' * len(FIELDS))})",
                         [json.dumps(entry[f], default=str) if f in _JSON_FIELDS else entry[f] for f in FIELDS])
        self._db.commit()
        return entry

    def entries(self, ticket_id: str | None = None) -> list[dict]:
        sql = "SELECT * FROM decisions WHERE run_id = ?" + (" AND ticket_id = ?" if ticket_id else "") \
              + " ORDER BY timestamp, rowid"
        rows = self._db.execute(sql, (self.run_id, ticket_id) if ticket_id else (self.run_id,)).fetchall()
        out = []
        for row in rows:
            entry = dict(zip(FIELDS, row))
            for f in _JSON_FIELDS:
                entry[f] = json.loads(entry[f]) if entry[f] else None
            out.append(entry)
        return out

    def final_actions(self) -> dict[str, str]:
        """Each ticket's last action in this run: auto_respond (sent), escalate or block."""
        last: dict[str, str] = {}
        for entry in self.entries():
            if entry["action_taken"] != "proceed":
                last[entry["ticket_id"]] = entry["action_taken"]
        return last

    def reconcile(self, ticket_ids: list[str]) -> dict:
        """Coverage check (governance framework): every processed ticket has a routing decision and a final
        outcome, and nothing in the log belongs to a ticket that was not processed."""
        entries = self.entries()
        logged = {e["ticket_id"] for e in entries}
        routed = {e["ticket_id"] for e in entries if e["stage"] == "routing"}
        final = self.final_actions()
        expected = set(ticket_ids)
        return {
            "tickets_processed": len(ticket_ids), "tickets_in_log": len(logged), "decisions_logged": len(entries),
            "missing_from_log": sorted(expected - logged), "missing_routing": sorted(expected - routed),
            "missing_outcome": sorted(expected - set(final)), "unexpected_in_log": sorted(logged - expected),
            "reconciled": expected == logged == routed == set(final),
        }

    def export_jsonl(self, path: str | Path) -> int:
        entries = self.entries()
        with open(path, "w", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        return len(entries)

    def close(self) -> None:
        self._db.close()
