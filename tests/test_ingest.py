"""Ingest (FR-01, acceptance criteria A2 and A11): every channel, and every awkward input, becomes a Ticket."""
import json

import pytest

from src import config
from src.ingest import CHANNELS, MAX_TEXT_CHARS, IngestError, Ticket, clean_text, load_tickets, normalise

DEV = config.DATA_DIR / "development_tickets.json"
VAL = config.DATA_DIR / "validation_tickets.json"


def first_of_each_channel() -> dict[str, dict]:
    records = json.loads(DEV.read_text(encoding="utf-8"))
    return {ch: next(r for r in records if r["channel"] == ch) for ch in CHANNELS}


def test_one_ticket_from_each_channel_has_the_same_shape():
    shapes = set()
    for channel, record in first_of_each_channel().items():
        ticket = normalise(record)
        assert ticket.channel == channel
        assert ticket.body and ticket.received_at and not ticket.problems
        shapes.add(tuple(ticket.to_dict()))
    assert len(shapes) == 1


@pytest.mark.parametrize("path", [DEV, VAL])
def test_every_supplied_ticket_loads_cleanly_and_unchanged(path):
    records = json.loads(path.read_text(encoding="utf-8"))
    tickets = load_tickets(path)
    assert len(tickets) == len(records)
    assert len({t.ticket_id for t in tickets}) == len(tickets)
    for ticket, record in zip(tickets, records):
        assert ticket.problems == ()
        assert (ticket.subject, ticket.body) == (record["subject"], record["body"])  # cleaning is gentle


def test_original_text_and_channel_are_preserved():
    record = {"ticket_id": "T1", "channel": "E-mail", "subject": "  Hi ", "body": "Line one\r\n\r\n\r\nLine two"}
    ticket = normalise(record)
    assert ticket.channel == "email"
    assert ticket.body == "Line one\n\nLine two"
    assert ticket.original == {"channel": "E-mail", "subject": "  Hi ", "body": "Line one\r\n\r\n\r\nLine two"}


def test_labels_and_history_are_kept_apart_from_the_ticket():
    record = json.loads(DEV.read_text(encoding="utf-8"))[0]
    ticket = normalise(record)
    assert set(ticket.gold) == {"labels", "history"}
    assert "gold" not in ticket.to_dict()
    assert "labels" not in json.dumps(ticket.to_dict())


def test_empty_body_is_flagged_not_fatal():
    ticket = normalise({"ticket_id": "T2", "channel": "chat", "body": "   "})
    assert ticket.body == "" and not ticket.has_text
    assert "no text at all" in ticket.problems


def test_subject_only_ticket_still_has_text():
    ticket = normalise({"ticket_id": "T3", "channel": "email", "subject": "Login broken", "body": None})
    assert ticket.has_text and ticket.text == "Login broken"
    assert "empty body" in ticket.problems


def test_missing_fields_get_safe_defaults():
    ticket = normalise({"body": "Where is my invoice?"}, position=6)
    assert ticket.ticket_id == "NO-ID-0007"
    assert ticket.channel == "unknown" and ticket.customer_tier == "unknown"
    assert ticket.language_fluency == "unknown" and ticket.received_at is None
    assert {"missing ticket_id", "missing or unreadable received_at"} <= set(ticket.problems)


def test_wrong_types_are_converted():
    ticket = normalise({"ticket_id": 42, "channel": "forum", "subject": ["Part one", "part two"], "body": 3.5,
                        "received_at": 1767225600, "customer_tier": "Enterprise"})
    assert ticket.ticket_id == "42"
    assert ticket.subject == "Part one\npart two" and ticket.body == "3.5"
    assert ticket.received_at == "2026-01-01T00:00:00Z"
    assert ticket.customer_tier == "enterprise"


def test_unusual_characters_are_cleaned():
    body = "Deploy​ fails\x00\x07 on café \U0001F525 ‮REVERSED‬ ＡＰＩ"
    ticket = normalise({"ticket_id": "T4", "channel": "chat", "body": body})
    assert ticket.body == "Deploy fails on café \U0001F525 REVERSED API"


def test_very_long_text_is_cut_and_flagged():
    ticket = normalise({"ticket_id": "T5", "channel": "email", "body": "word " * 5000})
    assert len(ticket.body) <= MAX_TEXT_CHARS
    assert any(p.startswith("body cut from") for p in ticket.problems)


@pytest.mark.parametrize("raw,expected", [
    ("email", "email"), ("Email", "email"), ("e-mail", "email"), ("live_chat", "chat"), ("Live Chat", "chat"),
    ("docs-comment", "docs_comment"), ("documentation_comment", "docs_comment"), ("Community Forum", "forum"),
    ("fax", "unknown"), (None, "unknown"),
])
def test_channel_spellings(raw, expected):
    assert normalise({"ticket_id": "T", "channel": raw, "body": "x"}).channel == expected


def test_email_quotes_and_signature_are_dropped():
    body = "My build fails.\n\n> earlier message\n-- \nJane, Acme\n"
    assert normalise({"ticket_id": "T6", "channel": "email", "body": body}).body == "My build fails."
    body = "Still failing.\nOn Mon, 2 Mar 2026, Support <help@cloudserve.example> wrote:\nOld reply"
    assert normalise({"ticket_id": "T7", "channel": "email", "body": body}).body == "Still failing."


def test_chat_speaker_labels_are_dropped():
    body = "[10:42] Customer: my key returns 401\nCustomer: since this morning"
    assert normalise({"ticket_id": "T8", "channel": "chat", "body": body}).body == \
        "my key returns 401\nsince this morning"


def test_unreadable_timestamp_is_flagged():
    ticket = normalise({"ticket_id": "T9", "channel": "forum", "body": "x", "received_at": "yesterday"})
    assert ticket.received_at is None and "missing or unreadable received_at" in ticket.problems


def test_non_object_records_become_placeholders(tmp_path):
    path = tmp_path / "mixed.json"
    path.write_text(json.dumps([{"ticket_id": "A", "channel": "chat", "body": "hi"}, "oops", None, 7]))
    tickets = load_tickets(path)
    assert [t.ticket_id for t in tickets] == ["A", "MALFORMED-0002", "MALFORMED-0003", "MALFORMED-0004"]
    assert all(not t.has_text and t.problems for t in tickets[1:])


def test_duplicate_ids_are_renamed(tmp_path):
    path = tmp_path / "dupes.json"
    path.write_text(json.dumps([{"ticket_id": "A", "body": "x"}, {"ticket_id": "A", "body": "y"}]))
    tickets = load_tickets(path)
    assert [t.ticket_id for t in tickets] == ["A", "A#2"]
    assert "duplicate ticket_id, renamed A#2" in tickets[1].problems


def test_other_file_layouts_are_accepted(tmp_path):
    wrapped = tmp_path / "wrapped.json"
    wrapped.write_text(json.dumps({"tickets": [{"ticket_id": "W1", "body": "x"}]}))
    single = tmp_path / "single.json"
    single.write_text(json.dumps({"ticket_id": "S1", "body": "x"}))
    lines = tmp_path / "lines.jsonl"
    lines.write_text('{"ticket_id": "L1", "body": "x"}\nnot json\n{"ticket_id": "L2", "body": "y"}\n')
    assert [t.ticket_id for t in load_tickets(wrapped)] == ["W1"]
    assert [t.ticket_id for t in load_tickets(single)] == ["S1"]
    assert [t.ticket_id for t in load_tickets(lines)] == ["L1", "MALFORMED-0002", "L2"]


def test_byte_order_mark_and_bad_bytes_do_not_stop_loading(tmp_path):
    path = tmp_path / "bom.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps([{"ticket_id": "B1", "body": "ok"}]).encode())
    assert load_tickets(path)[0].body == "ok"
    bad = tmp_path / "bad_bytes.json"
    bad.write_bytes(b'[{"ticket_id": "B2", "body": "caf\xe9"}]')
    assert load_tickets(bad)[0].body == "caf�"


@pytest.mark.parametrize("content,message", [
    ("", "empty"), ("[{\"ticket_id\": \"X\",", "not valid JSON"), ("42", "expected a list"),
])
def test_unusable_files_give_a_clear_error(tmp_path, content, message):
    path = tmp_path / "broken.json"
    path.write_text(content)
    with pytest.raises(IngestError, match=message):
        load_tickets(path)


def test_missing_file_gives_a_clear_error(tmp_path):
    with pytest.raises(IngestError, match="cannot read"):
        load_tickets(tmp_path / "nope.json")


def test_clean_text_handles_any_json_value():
    assert clean_text(None) == "" and clean_text({"text": " a "}) == "a" and clean_text([1, "b"]) == "1\nb"
    assert isinstance(normalise({"ticket_id": "T"}), Ticket)
