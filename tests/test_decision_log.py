"""Decision log (FR-10, NFR-05; acceptance criterion A8): governance-framework fields, and exact reconciliation."""
import json

import pytest

from src.decision_log import DecisionLog, summarise_input

GOVERNANCE_FIELDS = {"decision_id", "timestamp", "ticket_id", "stage", "input_summary", "model", "prediction",
                     "alternatives", "sources_used", "threshold_applied", "action_taken", "reason",
                     "guardrail_results", "prompt_version", "requirement_ids"}


@pytest.fixture
def log(tmp_path):
    log = DecisionLog(tmp_path / "decisions.db", run_id="run-test")
    yield log
    log.close()


def test_records_carry_every_governance_field(log):
    log.record(ticket_id="T1", stage="routing", action_taken="escalate", reason="no documentation answers this",
               prediction={"value": "billing_query", "confidence": 0.62}, threshold_applied=0.9,
               sources_used=[{"doc_id": "DOC-BILL-001", "score": 0.41}], requirement_ids=["FR-05"])
    (entry,) = log.entries()
    assert GOVERNANCE_FIELDS <= set(entry)
    assert entry["prediction"]["confidence"] == 0.62 and entry["threshold_applied"] == 0.9
    assert entry["requirement_ids"] == ["FR-05"]


def test_unknown_stage_or_action_is_refused(log):
    with pytest.raises(ValueError):
        log.record(ticket_id="T1", stage="retrieval", action_taken="proceed", reason="x")
    with pytest.raises(ValueError):
        log.record(ticket_id="T1", stage="routing", action_taken="maybe", reason="x")


def test_final_action_is_the_last_decision_that_is_not_proceed(log):
    log.record(ticket_id="T1", stage="classification", action_taken="proceed", reason="x")
    log.record(ticket_id="T1", stage="routing", action_taken="auto_respond", reason="x")
    log.record(ticket_id="T1", stage="generation", action_taken="proceed", reason="x")
    log.record(ticket_id="T1", stage="validation", action_taken="block", reason="x")
    assert log.final_actions() == {"T1": "block"}


def test_reconciliation_is_exact_or_names_the_gap(log):
    for ticket in ("T1", "T2"):
        log.record(ticket_id=ticket, stage="routing", action_taken="escalate", reason="x")
    assert log.reconcile(["T1", "T2"])["reconciled"]
    result = log.reconcile(["T1", "T2", "T3"])
    assert not result["reconciled"] and result["missing_from_log"] == ["T3"]


def test_other_runs_in_the_same_file_are_kept_apart(tmp_path):
    first = DecisionLog(tmp_path / "d.db", run_id="run-1")
    first.record(ticket_id="T1", stage="routing", action_taken="escalate", reason="x")
    second = DecisionLog(tmp_path / "d.db", run_id="run-2")
    assert second.entries() == [] and len(first.entries()) == 1


def test_export_writes_one_json_line_per_decision(log, tmp_path):
    log.record(ticket_id="T1", stage="routing", action_taken="escalate", reason="x")
    log.record(ticket_id="T2", stage="routing", action_taken="auto_respond", reason="y")
    path = tmp_path / "decisions.jsonl"
    assert log.export_jsonl(path) == 2
    assert [json.loads(line)["ticket_id"] for line in path.read_text().splitlines()] == ["T1", "T2"]


def test_input_summary_is_one_short_line():
    assert summarise_input("a\n\n b   c") == "a b c"
    assert len(summarise_input("word " * 100)) <= 160
