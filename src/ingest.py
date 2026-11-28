"""Ingest: turn tickets from any of the four channels into one normalised representation.

Requirement FR-01 (acceptance criterion A2). Every record in an input file becomes exactly one Ticket, even
when it is empty or malformed, so that tickets processed always reconcile with tickets in the file. Anything
that had to be repaired is listed in Ticket.problems, and the pipeline escalates tickets it cannot answer.

The labels and history that come with the course datasets are kept in Ticket.gold. They exist only to score
the system afterwards; nothing in the pipeline may read them.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

CHANNELS = ("email", "chat", "docs_comment", "forum")
TIERS = ("standard", "business", "enterprise")
FLUENCY = ("fluent", "non_fluent")
MAX_TEXT_CHARS = 4000  # longer text is cut, which keeps model prompts small; the supplied tickets are under 250

# Other spellings of a channel that an upstream system might send.
CHANNEL_ALIASES = {
    "e-mail": "email", "mail": "email",
    "live_chat": "chat", "livechat": "chat", "live chat": "chat",
    "docs": "docs_comment", "doc_comment": "docs_comment", "documentation_comment": "docs_comment",
    "docs comment": "docs_comment", "comment": "docs_comment",
    "community": "forum", "community_forum": "forum", "community forum": "forum",
}
TIER_ALIASES = {"small business": "business", "small_business": "business", "smb": "business",
                "ent": "enterprise", "free": "standard", "basic": "standard"}

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"))
_EMAIL_REPLY_HEADER = re.compile(r"^\s*On .{1,200} wrote:\s*$", re.MULTILINE)
_CHAT_PREFIX = re.compile(r"^\s*(\[\d{1,2}:\d{2}(:\d{2})?\]\s*)?(customer|user|client|visitor)\s*:\s*",
                          re.IGNORECASE | re.MULTILINE)


class IngestError(ValueError):
    """The input file cannot be read as tickets at all. The message says why."""


@dataclass(frozen=True)
class Ticket:
    ticket_id: str
    channel: str                 # one of CHANNELS, or "unknown"
    subject: str                 # cleaned; chat tickets have none
    body: str                    # cleaned
    received_at: str | None      # ISO 8601 in UTC, or None when missing or unreadable
    customer_id: str
    customer_name: str
    customer_tier: str           # one of TIERS, or "unknown"
    customer_region: str
    language_fluency: str        # one of FLUENCY, or "unknown"
    problems: tuple[str, ...] = ()
    original: dict = field(default_factory=dict, repr=False)   # untouched channel, subject and body
    gold: dict | None = field(default=None, repr=False)        # labels and history, for evaluation only

    @property
    def text(self) -> str:
        """Subject and body together, as the customer wrote them (after cleaning)."""
        return "\n".join(part for part in (self.subject, self.body) if part)

    @property
    def has_text(self) -> bool:
        return bool(self.body or self.subject)

    def to_dict(self, include_gold: bool = False) -> dict:
        data = asdict(self)
        data["problems"] = list(self.problems)
        if not include_gold:
            data.pop("gold")
        return data


# ---------------------------------------------------------------- cleaning helpers

def _as_text(value) -> str:
    """Any JSON value as text: None becomes empty, lists are joined line by line, numbers become strings."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(_as_text(item) for item in value)
    if isinstance(value, dict):
        return _as_text(value.get("text") or value.get("body") or json.dumps(value, ensure_ascii=False))
    return str(value)


def clean_text(value) -> str:
    """Normalise Unicode, drop invisible and control characters, and tidy whitespace."""
    text = unicodedata.normalize("NFKC", _as_text(value)).translate(_ZERO_WIDTH)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_email_extras(body: str) -> str:
    """Drop quoted earlier messages and the signature, which repeat old text rather than ask anything."""
    match = _EMAIL_REPLY_HEADER.search(body)
    if match:
        body = body[:match.start()]
    kept = []
    for line in body.split("\n"):
        if line.strip() == "--":  # the "-- " signature marker (clean_text has already dropped its space)
            break
        if not line.startswith(">"):
            kept.append(line)
    return "\n".join(kept).strip()


def _strip_chat_extras(body: str) -> str:
    """Drop timestamps and speaker labels such as '[10:42] Customer:' from chat transcripts."""
    return _CHAT_PREFIX.sub("", body).strip()


def _one_of(value, allowed: tuple[str, ...], aliases: dict[str, str]) -> str | None:
    """The allowed value this spelling means ('E-mail', 'live chat', 'non-fluent'...), or None."""
    raw = clean_text(value).lower()
    for key in (raw, raw.replace("-", "_"), raw.replace("_", " "), raw.replace("-", " ")):
        key = aliases.get(key, key)
        if key in allowed:
            return key
    return None


def _timestamp(value) -> str | None:
    """ISO 8601 (with Z or an offset, or without a zone, read as UTC) or Unix seconds, as UTC with a Z."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            moment = datetime.fromtimestamp(value, tz=timezone.utc)
        else:
            moment = datetime.fromisoformat(clean_text(value).replace("Z", "+00:00"))
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _limit(text: str, label: str, problems: list[str]) -> str:
    if len(text) > MAX_TEXT_CHARS:
        problems.append(f"{label} cut from {len(text)} to {MAX_TEXT_CHARS} characters")
        return text[:MAX_TEXT_CHARS].rstrip()
    return text


# ---------------------------------------------------------------- normalisation

def normalise(record, position: int = 0) -> Ticket:
    """One raw record (any channel, possibly malformed) to a Ticket. Never raises."""
    if not isinstance(record, dict):
        snippet = repr(record)[:200]
        return Ticket(ticket_id=f"MALFORMED-{position + 1:04d}", channel="unknown", subject="", body="",
                      received_at=None, customer_id="", customer_name="", customer_tier="unknown",
                      customer_region="unknown", language_fluency="unknown",
                      problems=(f"record {position + 1} is not a ticket object: {snippet}",),
                      original={"record": snippet})
    problems: list[str] = []

    ticket_id = clean_text(record.get("ticket_id"))
    if not ticket_id:
        ticket_id = f"NO-ID-{position + 1:04d}"
        problems.append("missing ticket_id")

    raw_channel = record.get("channel")
    channel = _one_of(raw_channel, CHANNELS, CHANNEL_ALIASES)
    if channel is None:
        problems.append(f"unknown channel {clean_text(raw_channel)[:40]!r}")
        channel = "unknown"

    subject = clean_text(record.get("subject"))
    body = clean_text(record.get("body"))
    if channel == "email":
        body = _strip_email_extras(body)
    elif channel == "chat":
        body = _strip_chat_extras(body)
    subject = _limit(subject, "subject", problems)
    body = _limit(body, "body", problems)
    if not body:
        problems.append("empty body" if subject else "no text at all")

    received_at = _timestamp(record.get("received_at"))
    if received_at is None:
        problems.append("missing or unreadable received_at")

    tier = _one_of(record.get("customer_tier"), TIERS, TIER_ALIASES)
    if tier is None:
        problems.append("unknown customer_tier (treated as standard for plan rules)")
    fluency = _one_of(record.get("language_fluency"), FLUENCY, {"nonfluent": "non_fluent", "non fluent": "non_fluent"})
    region = clean_text(record.get("customer_region")).lower().replace(" ", "_").replace("-", "_")

    gold = {key: record[key] for key in ("labels", "history") if isinstance(record.get(key), dict)} or None
    original = {"channel": raw_channel, "subject": record.get("subject"), "body": record.get("body")}

    return Ticket(
        ticket_id=ticket_id, channel=channel, subject=subject, body=body, received_at=received_at,
        customer_id=clean_text(record.get("customer_id")), customer_name=clean_text(record.get("customer_name")),
        customer_tier=tier or "unknown", customer_region=region or "unknown",
        language_fluency=fluency or "unknown", problems=tuple(problems), original=original, gold=gold,
    )


def _records_from(text: str) -> list:
    """A JSON list, an object holding a 'tickets' list, a single ticket object, or JSON Lines."""
    stripped = text.strip()
    if not stripped:
        raise IngestError("the file is empty")
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as error:
        if not stripped.startswith("{"):
            raise IngestError(f"not valid JSON (line {error.lineno}, column {error.colno}: {error.msg})") from None
        records = []  # JSON Lines: one ticket object per line
        for line in stripped.splitlines():
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    records.append(line[:200])  # kept so the count still reconciles; becomes MALFORMED-n
        if not any(isinstance(r, dict) for r in records):
            raise IngestError(f"not valid JSON (line {error.lineno}, column {error.colno}: {error.msg})") from None
        return records
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("tickets"), list):
        return data["tickets"]
    if isinstance(data, dict):
        return [data]
    raise IngestError(f"expected a list of tickets, found {type(data).__name__}")


def load_tickets(path: str | Path) -> list[Ticket]:
    """Every record in the file as a Ticket, in file order. Duplicate IDs get a suffix so each stays traceable."""
    path = Path(path)
    try:
        text = path.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError as error:
        raise IngestError(f"cannot read {path}: {error.strerror or error}") from None
    tickets = [normalise(record, i) for i, record in enumerate(_records_from(text))]

    seen: dict[str, int] = {}
    unique = []
    for ticket in tickets:
        count = seen.get(ticket.ticket_id, 0) + 1
        seen[ticket.ticket_id] = count
        if count > 1:
            new_id = f"{ticket.ticket_id}#{count}"
            ticket = replace(ticket, ticket_id=new_id,
                             problems=ticket.problems + (f"duplicate ticket_id, renamed {new_id}",))
        unique.append(ticket)
    return unique
