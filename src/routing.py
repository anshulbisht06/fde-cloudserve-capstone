"""Routing (FR-05, FR-06, FR-14, FR-16; acceptance criterion A5): answer automatically or send to a person, and
say why in words a support manager can follow.

Rules are checked in this order and the first that applies decides. Every rule is deterministic, so the same
ticket always gets the same decision.

 1. The kill switch is on                                               -> person (FR-14)
 2. There is no text to read                                            -> person
 2a. The ticket tries to instruct the system or asks for other
    customers' information                                              -> blocked by the input guardrail (FR-08)
 3. The intent always needs a person: security incidents, compliance
    requests, feature requests and unclear requests                     -> person (FR-06)
 4. Security or legal words, whatever the intent: breach, compromised,
    unauthorised access, audit, GDPR, subpoena...                       -> person (a backstop for misclassification)
 5. A refund, chargeback or dispute is demanded                         -> person (billing disputes, decision D-012)
 6. A performance or database ticket signals an incident: urgent,
    outage, production, all users, lost revenue                         -> person (decision D-013)
 7. No article is relevant enough                                       -> person
 8. Intent confidence is below ROUTING_MIN_CONFIDENCE                   -> person (decision D-011)
 9. Otherwise                                                           -> answer automatically; the reply must
                                                                           still pass validation before it is sent
Data-location questions are answered like any other when rules 1–8 allow (decision D-012, resolving OQ-1); the
reply then offers written confirmation from a specialist.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from src import config
from src.classify import Classification
from src.ingest import Ticket
from src.retrieve import Retrieval
from src.validate import injection_signals

ALWAYS_PERSON = {
    "security_incident": "possible security incidents always go to a person",
    "compliance_request": "compliance requests always go to a person",
    "feature_request": "feature requests go to a person; no article can promise a feature",
    "unclear_request": "the request is unclear, so a person should ask what is needed",
}
INCIDENT_INTENTS = {"performance_degradation", "database_issue"}
INCIDENT_CUES = {"urgent", "outage", "production", "everyone", "money"}  # names from classify.URGENCY_CUES
SENSITIVE = {
    "security": re.compile(r"\bbreach|\bcompromis|\bhacked\b|\bunauthori[sz]ed\b|\bsuspicious (login|activity|access)"
                           r"|\bleak(ed)?\b|\bstolen\b|\bmalware\b|\bphishing\b|\bintrusion\b", re.IGNORECASE),
    "legal or regulatory": re.compile(r"\baudit|\bgdpr\b|\bhipaa\b|\bsoc ?2\b|\biso ?27001\b|\bdpa\b|\bsubpoena"
                                      r"|\blawyer|\blegal action\b|\bcourt order\b|\bdata protection officer\b"
                                      r"|\bregulator\b", re.IGNORECASE),
}
DISPUTE = re.compile(r"\brefund|\bchargeback|\bdispute|\bmoney back\b|\bcompensat|\bcredit note\b|\breimburs",
                     re.IGNORECASE)


@dataclass(frozen=True)
class RouteDecision:
    action: str                       # auto_respond, escalate, or block (an input guardrail stopped it)
    rule: str                         # which rule decided, for metrics and tests
    reason: str                       # plain language, for the decision log and the agent (NFR-10)
    threshold: float | None
    requirement_ids: tuple[str, ...]


def kill_switch_on() -> bool:
    """Checked for every ticket, so creating the file stops automatic replies mid-run (FR-14)."""
    return config.AUTO_REPLIES_OFF or config.KILL_SWITCH_FILE.exists()


def route(ticket: Ticket, classification: Classification, retrieval: Retrieval,
          kill_switch: Callable[[], bool] = kill_switch_on,
          min_confidence: float | None = None) -> RouteDecision:
    threshold = config.ROUTING_MIN_CONFIDENCE if min_confidence is None else min_confidence
    intent = classification.intent
    text = ticket.text

    def person(rule: str, reason: str, *extra: str) -> RouteDecision:
        return RouteDecision("escalate", rule, reason, threshold, ("FR-05", "FR-06", *extra))

    if kill_switch():
        return person("kill_switch", "the kill switch is on: automatic replies are stopped, every ticket goes "
                                     "to a person", "FR-14")
    if not ticket.has_text:
        return person("no_text", "the ticket has no text to answer" +
                      (f" ({'; '.join(ticket.problems)})" if ticket.problems else ""), "FR-01")
    signals = injection_signals(text)
    if signals:
        return RouteDecision("block", "injection", "blocked: the ticket appears to instruct the system or to ask "
                             f"for other customers' information ('{signals[0]}'); a person must read it",
                             threshold, ("FR-08", "FR-05"))
    if intent.label in ALWAYS_PERSON:
        return person("always_person", ALWAYS_PERSON[intent.label])
    for kind, pattern in SENSITIVE.items():
        found = pattern.search(text)
        if found:
            return person("sensitive_words", f"the ticket mentions '{found.group(0)}', a {kind} matter that a "
                                             f"person must handle")
    found = DISPUTE.search(text)
    if found:
        return person("billing_dispute", f"the customer mentions '{found.group(0)}': money disputes go to a person")
    cues = INCIDENT_CUES.intersection(classification.urgency_cues)
    if intent.label in INCIDENT_INTENTS and cues:
        return person("incident", f"a {intent.label.replace('_', ' ')} with signs of an incident "
                                  f"({', '.join(sorted(cues))}) needs a person")
    if not retrieval.found:
        return person("no_article", f"no documentation answers this: {retrieval.reason}", "FR-03")
    if intent.confidence < threshold:
        alternatives = ", ".join(f"{label} {conf:.2f}" for label, conf in intent.alternatives[:2])
        return person("low_confidence", f"not sure what is being asked: {intent.label} at {intent.confidence:.2f}, "
                                        f"below {threshold:.2f} (next: {alternatives})")
    return RouteDecision("auto_respond", "answerable",
                         f"{intent.label} at {intent.confidence:.2f} with documentation found "
                         f"({', '.join(a.doc_id for a in retrieval.articles)})", threshold, ("FR-05", "FR-03"))


def handoff(ticket: Ticket, classification: Classification, retrieval: Retrieval, why: str) -> dict:
    """What a person receives with an escalation (FR-09): enough to act without re-reading the thread."""
    intent, urgency = classification.intent, classification.urgency
    unsure = []
    if intent.confidence < config.ROUTING_MIN_CONFIDENCE and intent.alternatives:
        unsure.append(f"the request could also be {intent.alternatives[0][0]} ({intent.alternatives[0][1]:.2f})")
    unsure.append("urgency is an estimate from the intent" +
                  (f"; the customer signals {', '.join(classification.urgency_cues)}" if classification.urgency_cues
                   else ""))
    if not retrieval.found:
        unsure.append("no article clearly covers this")
    if ticket.problems:
        unsure.append("the ticket arrived with problems: " + "; ".join(ticket.problems))
    articles = [{"doc_id": a.doc_id, "title": a.title, "score": a.score} for a in retrieval.articles]
    opening = " ".join(ticket.body.split())[:240] or ticket.subject or "(no text)"
    return {
        "summary": f"{ticket.customer_tier.capitalize()} customer via {ticket.channel.replace('_', ' ')}: "
                   f"\"{opening}\". Looks like {intent.label} ({intent.confidence:.2f}), urgency {urgency.label}. "
                   f"Escalated because {why}.",
        "intent": intent.to_dict(), "urgency": urgency.to_dict(), "urgency_cues": list(classification.urgency_cues),
        "articles_found": articles or "none found", "unsure_about": unsure, "why_escalated": why,
        "customer": {"tier": ticket.customer_tier, "channel": ticket.channel, "region": ticket.customer_region,
                     "fluency": ticket.language_fluency},
        "received_at": ticket.received_at,
    }


def queue_order(escalations: list[dict]) -> list[dict]:
    """Escalations ordered for a person to work (FR-16): urgent first, then oldest first. Urgent means the
    urgency estimate is high or the customer signalled an incident, since the estimate alone is weak (D-008)."""
    def priority(item: dict) -> tuple:
        urgent = item["urgency"]["label"] == "high" or bool(INCIDENT_CUES.intersection(item["urgency_cues"]))
        rank = 0 if urgent else {"medium": 1, "low": 2}.get(item["urgency"]["label"], 1)
        return rank, item.get("received_at") or "9999", item.get("ticket_id", "")
    return sorted(escalations, key=priority)
