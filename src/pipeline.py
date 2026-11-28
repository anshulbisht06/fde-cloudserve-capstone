"""The pipeline: one LangGraph graph that takes a ticket from arrival to a sent reply or a logged escalation, and
writes every decision to the decision log.

    classify -> retrieve -> route --answer--> generate --draft--> validate --pass--> send
                              |                   |                    |
                              +---- person -------+---- no draft ------+---- block --> escalate

Any unexpected error on a ticket is caught and logged as an escalation with the error as the reason, and the run
carries on (FR-13). So every ticket ends with a logged outcome (A8, A9), and the harness never stops part-way.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from src.classify import Classification, Prediction, TicketClassifier
from src.corpus import Corpus
from src.decision_log import DecisionLog, summarise_input
from src.generate import Draft, Generator
from src.ingest import Ticket
from src.retrieve import Retrieval, Retriever
from src.routing import RouteDecision, handoff, kill_switch_on, route
from src.validate import ValidationResult, validate


class TicketState(TypedDict, total=False):
    ticket: Ticket
    classification: Classification
    retrieval: Retrieval
    route: RouteDecision
    draft: Draft
    validation: ValidationResult
    outcome: dict
    timings: dict


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Pipeline:
    def __init__(self, classifier: TicketClassifier, retriever: Retriever, generator: Generator, log: DecisionLog,
                 corpus: Corpus, customer_names: set[str] | frozenset = frozenset(),
                 kill_switch: Callable[[], bool] = kill_switch_on):
        self.classifier, self.retriever, self.generator = classifier, retriever, generator
        self.log, self.corpus = log, corpus
        self.customer_names = set(customer_names)
        self.kill_switch = kill_switch
        self.graph = self._build()

    # ------------------------------------------------------------------ graph

    def _build(self):
        graph = StateGraph(TicketState)
        graph.add_node("classify", self._timed("classify", self._classify))
        graph.add_node("retrieve", self._timed("retrieve", self._retrieve))
        graph.add_node("route", self._timed("route", self._route))
        graph.add_node("generate", self._timed("generate", self._generate))
        graph.add_node("validate", self._timed("validate", self._validate))
        graph.add_node("send", self._send)
        graph.add_node("escalate", self._escalate)
        graph.add_edge(START, "classify")
        graph.add_edge("classify", "retrieve")
        graph.add_edge("retrieve", "route")
        graph.add_conditional_edges("route", lambda s: "generate" if s["route"].action == "auto_respond"
                                    else "escalate", {"generate": "generate", "escalate": "escalate"})
        graph.add_conditional_edges("generate", lambda s: "validate" if self._draft_goes_on(s["draft"])
                                    else "escalate", {"validate": "validate", "escalate": "escalate"})
        graph.add_conditional_edges("validate", lambda s: "send" if s["validation"].passed else "escalate",
                                    {"send": "send", "escalate": "escalate"})
        graph.add_edge("send", END)
        graph.add_edge("escalate", END)
        return graph.compile()

    @staticmethod
    def _timed(name: str, step):
        def run(state: TicketState) -> dict:
            started = time.perf_counter()
            update = step(state)
            timings = dict(state.get("timings") or {})
            timings[name] = round(1000 * (time.perf_counter() - started), 1)
            return {**update, "timings": timings}
        return run

    @staticmethod
    def _draft_goes_on(draft: Draft) -> bool:
        # a skipped draft still goes to validation, which records the guardrail block (A7)
        return draft.can_answer or draft.failure == "skipped_injection"

    # ------------------------------------------------------------------ steps

    def _classify(self, state: TicketState) -> dict:
        ticket = state["ticket"]
        result = self.classifier.classify(ticket)
        self.log.record(
            ticket_id=ticket.ticket_id, stage="classification", action_taken="proceed",
            reason=f"intent {result.intent.label} ({result.intent.confidence:.2f}), urgency {result.urgency.label} "
                   f"({result.urgency.confidence:.2f})",
            input_summary=summarise_input(ticket.text),
            model={"name": "intent classifier (TF-IDF + linear SVM)", "version": result.model_version},
            prediction={"value": result.intent.label, "confidence": result.intent.confidence},
            alternatives=[{"value": l, "confidence": c} for l, c in result.intent.alternatives],
            requirement_ids=["FR-02"],
            details={"urgency": result.urgency.to_dict(), "urgency_cues": list(result.urgency_cues),
                     "ticket_problems": list(ticket.problems)})
        return {"classification": result}

    def _retrieve(self, state: TicketState) -> dict:
        return {"retrieval": self.retriever.retrieve(state["ticket"])}

    def _route(self, state: TicketState) -> dict:
        ticket, classification, retrieval = state["ticket"], state["classification"], state["retrieval"]
        decision = route(ticket, classification, retrieval, kill_switch=self.kill_switch)
        self.log.record(
            ticket_id=ticket.ticket_id, stage="routing", action_taken=decision.action, reason=decision.reason,
            input_summary=summarise_input(ticket.text),
            prediction={"value": classification.intent.label, "confidence": classification.intent.confidence},
            sources_used=[{"doc_id": a.doc_id, "score": a.score} for a in retrieval.articles],
            threshold_applied=decision.threshold, requirement_ids=list(decision.requirement_ids),
            guardrail_results={"injection": "fail"} if decision.rule == "injection" else None,
            details={"rule": decision.rule, "retrieval": retrieval.reason,
                     "retrieval_threshold": retrieval.threshold, "best_similarity": retrieval.best_similarity})
        return {"route": decision}

    def _generate(self, state: TicketState) -> dict:
        ticket = state["ticket"]
        draft = self.generator.draft(ticket, state["classification"], state["retrieval"])
        goes_on = self._draft_goes_on(draft)
        scores = {a.doc_id: a.score for a in state["retrieval"].articles}
        self.log.record(
            ticket_id=ticket.ticket_id, stage="generation", action_taken="proceed" if goes_on else "escalate",
            reason=("drafted a reply citing " + ", ".join(draft.citations)) if draft.can_answer
            else (draft.reason + ("; validation records the block" if goes_on else "")),
            input_summary=summarise_input(ticket.text),
            model={"name": draft.model or "not called", "version": draft.model or ""},
            sources_used=[{"doc_id": c, "score": scores.get(c.split("#")[0])} for c in draft.citations],
            prompt_version=draft.prompt_version, requirement_ids=["FR-07"],
            details={"failure": draft.failure, "cached": draft.cached, "usage": draft.usage,
                     "points": len(draft.points), "notes": list(draft.notes)})
        return {"draft": draft}

    def _validate(self, state: TicketState) -> dict:
        ticket, draft = state["ticket"], state["draft"]
        result = validate(ticket.text, draft, state["retrieval"], self.corpus,
                          self.customer_names - {ticket.customer_name})
        self.log.record(
            ticket_id=ticket.ticket_id, stage="validation", action_taken="auto_respond" if result.passed else "block",
            reason="every check passed; the reply was sent" if result.passed else "blocked: " + "; ".join(result.problems),
            input_summary=summarise_input(ticket.text),
            sources_used=[{"doc_id": c} for c in draft.citations], guardrail_results=result.checks,
            prompt_version=draft.prompt_version,
            requirement_ids=["FR-08", "FR-07"] + (["FR-04"] if "plan note" in draft.notes else []),
            details={"unsupported_points": result.unsupported_points, "private_data": list(result.private_data),
                     # what was stopped, so a reviewer can judge the block; never stored if it held private data
                     "blocked_draft": None if result.passed else
                     ("withheld: the draft contained private data" if result.private_data else
                      [{"text": text, "source": source} for text, source in draft.points])})
        return {"validation": result}

    def _send(self, state: TicketState) -> dict:
        draft = state["draft"]
        return {"outcome": {"status": "answered", "reply": draft.reply, "citations": list(draft.citations),
                            "notes": list(draft.notes), "reason": "the reply passed every check"}}

    def _escalate(self, state: TicketState) -> dict:
        validation, draft = state.get("validation"), state.get("draft")
        if state["route"].action == "block":
            status, why = "blocked", state["route"].reason
        elif validation is not None and not validation.passed:
            status, why = "blocked", "a guardrail blocked the reply: " + "; ".join(validation.problems)
        elif draft is not None and not self._draft_goes_on(draft):
            status, why = "escalated", draft.reason
        else:
            status, why = "escalated", state["route"].reason
        return {"outcome": {"status": status, "reason": why,
                            "escalation": handoff(state["ticket"], state["classification"], state["retrieval"], why)}}

    # ------------------------------------------------------------------ one ticket

    def process(self, ticket: Ticket) -> dict:
        picked_up, started = _now(), time.perf_counter()
        try:
            state = self.graph.invoke({"ticket": ticket, "timings": {}})
            outcome = dict(state["outcome"])
        except Exception as error:  # never lose a ticket: log it as an escalation and carry on
            state = {}
            reason = f"an internal error stopped automatic handling ({type(error).__name__}: {error})"
            self.log.record(ticket_id=ticket.ticket_id, stage="routing", action_taken="escalate", reason=reason,
                            input_summary=summarise_input(ticket.text), requirement_ids=["FR-13"],
                            details={"rule": "internal_error"})
            unknown = Classification(Prediction("unclear_request", 0.0, ()), Prediction("medium", 0.0, ()), (), "")
            empty = Retrieval((), None, 0.0, "not reached")
            outcome = {"status": "escalated", "reason": reason,
                       "escalation": handoff(ticket, unknown, empty, reason)}
        classification, retrieval = state.get("classification"), state.get("retrieval")
        draft, decision, validation = state.get("draft"), state.get("route"), state.get("validation")
        outcome.update({
            "ticket_id": ticket.ticket_id, "channel": ticket.channel, "customer_tier": ticket.customer_tier,
            "received_at": ticket.received_at, "picked_up_at": picked_up, "responded_at": _now(),
            "response_seconds": round(time.perf_counter() - started, 3), "timings_ms": state.get("timings", {}),
            "rule": decision.rule if decision else "internal_error",
            "intent": classification.intent.to_dict() if classification else None,
            "urgency": classification.urgency.to_dict() if classification else None,
            "retrieval": retrieval.to_dict() if retrieval else None,
            "guardrails": validation.checks if validation else None,
            "model": {"name": draft.model, "prompt_version": draft.prompt_version, "cached": draft.cached,
                      "usage": draft.usage, "failure": draft.failure} if draft else None,
            "problems": list(ticket.problems),
        })
        return outcome
