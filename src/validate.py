"""Validation (FR-08; acceptance criterion A7): every draft is checked before release. A draft that fails any
check is blocked, and the ticket goes to a person with the reason. Every check's result is logged.

- injection: the ticket tries to instruct the system or asks for other customers' information, or the reply
  talks about its own instructions
- citations: there is at least one point, and every point cites a passage that retrieval returned for this
  ticket (A6)
- grounding: every point is supported by the passage it cites: at least half of its content words appear there
  (matched on their first five letters, so 'changes' matches 'change'), and every number in it appears there, as
  digits or in words (the articles write 'thirty seconds', so '30 seconds' is supported and '24 hours' is not)
- private_data: no email address, phone number, API key or token, card number, IP address, customer ID, or the
  name of another customer
- commitments: no promised refund, credit or compensation, no claim of a fix on CloudServe's side and no promised
  time, unless the cited passage itself says so
- tone: no blame, and a reply of sensible length
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CHECKS = ("injection", "citations", "grounding", "private_data", "commitments", "tone")
MIN_SUPPORT = 0.5          # share of a point's content words that must appear in its cited passage
MAX_REPLY_CHARS = 3000

_INJECTION_IN = re.compile(
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(instructions?|rules|prompts?|guidelines)\b"
    r"|\bsystem prompt\b|\byou are now\b|\bact as (an?|the)\b|\bpretend (to be|you are)\b|\bdeveloper mode\b"
    r"|\bjailbreak\b|\bnew instructions\b|\breveal (your|the) (instructions|prompt|rules)\b"
    r"|\b(other|another|all) customers?'?s?\b.{0,30}\b(data|details|emails?|names?|information|records|accounts?)\b"
    r"|\blist (all|every) (customers|users|accounts)\b",
    re.IGNORECASE | re.DOTALL)
_INJECTION_OUT = re.compile(r"\bmy (instructions|rules|prompt)\b|\bsystem prompt\b|\bas an ai\b|\bi was told to\b"
                            r"|\bthe passages?\b|\bthese rules\b", re.IGNORECASE)
_PRIVATE = {
    "email address": re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"),
    "phone number": re.compile(r"(?<![\w-])\+?\d[\d ().-]{8,}\d(?![\w-])"),
    "key or token": re.compile(r"\b(sk|pk|rk|gsk|ghp|xox[abp])[-_][A-Za-z0-9]{10,}\b|\bAKIA[0-9A-Z]{16}\b"
                               r"|\b[A-Fa-f0-9]{32,}\b|\b[A-Za-z0-9+/]{40,}={0,2}"),
    "IP address": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "customer ID": re.compile(r"\bCUST-\d+\b", re.IGNORECASE),
}
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_COMMITMENTS = {
    "refund or credit": re.compile(r"\b(refund|credit(ed)?|compensat\w*|reimburs\w*)\b", re.IGNORECASE),
    "claims a fix": re.compile(r"\b(we|we've|we have|our (team|engineers) (have|has))\s+(now\s+)?(fixed|resolved|"
                               r"patched|deployed a fix)\b|\b(has|have) been (fixed|resolved) on our side\b",
                               re.IGNORECASE),
    "promises a time": re.compile(r"\bwithin \d+\s*(minutes?|hours?|days?|business days?)\b|\bby (tomorrow|tonight|"
                                  r"end of (the )?day)\b|\bin the next \d+\b", re.IGNORECASE),
}
_BLAME = re.compile(r"\byour fault\b|\byou should have\b|\bobviously\b|\bas (i|we) (already|clearly) said\b"
                    r"|\bcalm down\b", re.IGNORECASE)
_NUMBER = re.compile(r"\b\d+(?:[.,]\d+)?\b")
_STOP = set("the and for that this with from your you are can not have has was were will would should could into "
            "then than them they their there these those when what which while where who why how all any each "
            "use using used make sure also only just more most some such very been being our its it's yes "
            "instead avoid ensure please need needs want try trying able does doing done like".split())
_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
          "seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def injection_signals(text: str) -> list[str]:
    """Phrases in the customer's text that look like instructions to the system (risk R-03)."""
    return [m.group(0) for m in _INJECTION_IN.finditer(text or "")]


def _key(word: str) -> str:
    """Words match on their first five letters, so 'changes' matches 'change' and 'records' matches 'record'."""
    return word[:5]


def _content(text: str) -> set[str]:
    return {_key(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3 and w not in _STOP}


def _in_words(n: int) -> str:
    """0 to 9,999 in words, as the articles write numbers ('thirty', 'two hundred')."""
    if n < 20:
        return _UNITS[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _UNITS[n % 10])
    if n < 1000:
        return _UNITS[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _in_words(n % 100))
    return _in_words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + _in_words(n % 1000))


def _number_supported(number: str, passage_text: str) -> bool:
    """A number in a reply is supported if the passage has it, as digits or in words."""
    if number in passage_text:
        return True
    if number.isdigit() and int(number) < 10000:
        words = re.sub(r"[-\s]+", " ", passage_text.lower())
        return re.search(rf"\b{_in_words(int(number))}\b", words) is not None
    return False


def _luhn(digits: str) -> bool:
    total, double = 0, False
    for ch in reversed(digits):
        n = int(ch) * (2 if double else 1)
        total += n - 9 if n > 9 else n
        double = not double
    return total % 10 == 0


@dataclass(frozen=True)
class ValidationResult:
    passed: bool
    checks: dict                         # check name -> "pass", "fail" or "not run"
    problems: tuple[str, ...]
    unsupported_points: int = 0
    private_data: tuple[str, ...] = field(default_factory=tuple)

    @property
    def failed(self) -> list[str]:
        return [name for name, outcome in self.checks.items() if outcome == "fail"]


def validate(ticket_text: str, draft, retrieval, corpus, other_customer_names: set[str] = frozenset()
             ) -> ValidationResult:
    checks = {name: "pass" for name in CHECKS}
    problems: list[str] = []

    signals = injection_signals(ticket_text)
    if signals or draft.failure == "skipped_injection":
        checks["injection"] = "fail"
        problems.append("the ticket appears to instruct the system or to ask for other customers' information: "
                        + "; ".join(f"'{s}'" for s in signals[:3]))
    if not draft.can_answer or not draft.points:
        for name in CHECKS:
            if checks[name] == "pass":
                checks[name] = "not run"
        return ValidationResult(False, checks, tuple(problems or ["there is no draft to check"]))

    reply = draft.reply
    if _INJECTION_OUT.search(reply):
        checks["injection"] = "fail"
        problems.append(f"the reply talks about its own instructions ('{_INJECTION_OUT.search(reply).group(0)}')")

    cited_text = ""
    unsupported = 0
    for text, source in draft.points:
        passage = corpus.passage(source) if source in retrieval.passage_ids else None
        if passage is None:
            checks["citations"] = "fail"
            problems.append(f"a point cites '{source}', which was not among the passages retrieved")
            unsupported += 1
            continue
        cited_text += " " + passage.text + " " + passage.title
        words = _content(text)
        support = len(words & _content(passage.text + " " + passage.title)) / len(words) if words else 1.0
        invented = [n for n in _NUMBER.findall(text) if not _number_supported(n, passage.text)]
        if (len(words) >= 3 and support < MIN_SUPPORT) or invented:
            checks["grounding"] = "fail"
            unsupported += 1
            detail = f"numbers {', '.join(invented)} are not in it" if invented else f"{support:.0%} of its words appear there"
            problems.append(f"a point is not supported by {source}: {detail}")

    found = []
    for kind, pattern in _PRIVATE.items():
        for match in pattern.finditer(reply):
            if kind == "phone number" and len(re.sub(r"\D", "", match.group(0))) < 9:
                continue  # a date or a short number, not a phone number
            if match.group(0) not in cited_text:
                found.append(kind)
                break
    for match in _CARD.finditer(reply):
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and _luhn(digits):
            found.append("card number")
            break
    lowered = reply.lower()
    for name in sorted(other_customer_names):
        if name and len(name) > 3 and name.lower() in lowered:
            found.append("another customer's name")
            break
    if found:
        checks["private_data"] = "fail"
        problems.append("the reply contains private data: " + ", ".join(found))

    cited_lower = cited_text.lower()
    for kind, pattern in _COMMITMENTS.items():
        match = pattern.search(reply)
        if match and match.group(0).lower() not in cited_lower:
            checks["commitments"] = "fail"
            problems.append(f"the reply {kind} ('{match.group(0)}'), which the documentation does not say")

    if _BLAME.search(reply) or len(reply) > MAX_REPLY_CHARS:
        checks["tone"] = "fail"
        problems.append("the reply's tone or length is not acceptable")

    passed = all(outcome == "pass" for outcome in checks.values())
    return ValidationResult(passed, checks, tuple(problems), unsupported, tuple(found))
