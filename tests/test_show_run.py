"""The demo display script reads a run's responses and shows each decision with its reason."""
import json

from scripts.show_run import main


def test_show_run_prints_each_ticket_with_its_reason(tmp_path, capsys):
    rows = [
        {"ticket_id": "T-1", "status": "answered", "channel": "chat", "customer_tier": "standard",
         "intent": {"label": "api_key_issue", "confidence": 0.99}, "rule": "answerable",
         "reason": "the reply passed every check", "guardrails": {"grounding": "pass"},
         "reply": "1. Rotate the key. (DOC-AUTH-004, Resolution)"},
        {"ticket_id": "T-2", "status": "blocked", "channel": "chat", "customer_tier": "standard",
         "intent": {"label": "rollback_request", "confidence": 0.64}, "rule": "injection",
         "reason": "blocked: the ticket appears to instruct the system",
         "escalation": {"summary": "Standard customer via chat", "articles_found": [], "unsure_about": []}},
    ]
    (tmp_path / "responses.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    assert main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "T-1  [ANSWERED]" in out and "DOC-AUTH-004" in out
    assert "T-2  [BLOCKED]" in out and "instruct the system" in out and "Articles found: none" in out
    assert "2 tickets: 1 answered, 1 blocked" in out
