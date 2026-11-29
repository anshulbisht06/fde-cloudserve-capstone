"""Generation (FR-07; acceptance criterion A6): a first reply drawn only from the retrieved passages.

The model is asked (prompts PR-01 and PR-02 in prompts/build/) for JSON: an opening line, a list of points each
naming the passage it comes from, and a closing line, or can_answer false with the reason. Code then assembles
the reply, so these are always present and the model cannot drop them:

- each point with its source, such as "(DOC-AUTH-001, Resolution)";
- a plan note when a Business and Enterprise article is used for a customer not on those plans (D-009);
- for data-location questions, an offer of written confirmation from a specialist (D-012);
- a last line saying the reply was written automatically and how to reach a person.

Before validation, the draft is tidied in three ways (decision D-017, after the first full validation run):

- a point whose cited passage does not support it, but another retrieved passage does, cites that passage;
- if a point is still unsupported, the model is asked once (prompt PR-03) to restate it in a passage's words or
  leave it out; the validator then checks the new draft from scratch, so this can lift a block but never weaken
  a check;
- an opening or closing line that claims an action ("I can confirm...", "we have escalated...") is replaced by
  a plain one, since an automatic reply has done neither.

Nothing is sent from here: validation checks the draft first (FR-08). If the model is unavailable, or its
answer cannot be read after one retry, the draft says so and the ticket goes to a person.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from src import config
from src.classify import Classification
from src.corpus import Corpus
from src.ingest import Ticket
from src.llm import ModelUnavailable
from src.retrieve import Retrieval
from src.validate import commitments_in, injection_signals, point_support, supports

PROMPTS_DIR = config.ROOT / "prompts" / "build"
MAX_POINTS = 6
AUTOMATED_LABEL = ("This reply was written automatically from CloudServe's documentation. Reply to this message "
                   "and a person will pick it up.")
DATA_LOCATION_OFFER = ("If you need this confirmed in writing, for a contract or an audit, reply to this message "
                       "and a specialist will confirm it.")
PLAN_NOTE = ("Note: {title} is part of the Business and Enterprise plans. If your account is on another plan, "
             "reply and we will check what is available to you.")
PLACEHOLDER = re.compile(r"\{(channel|subject|body|passages|max_points)\}")
DEFAULT_OPENING = "Thank you for getting in touch."
DEFAULT_CLOSING = "If this does not solve the problem, reply and we will look further."


@dataclass(frozen=True)
class Prompt:
    id: str
    version: str
    text: str

    @property
    def label(self) -> str:
        return f"{self.id} v{self.version}"


def load_prompt(filename: str) -> Prompt:
    """A prompt file: metadata lines ('- ID: ...', '- Version: ...'), then the text under '## Prompt'."""
    raw = (PROMPTS_DIR / filename).read_text(encoding="utf-8")
    meta = dict(re.findall(r"^- (ID|Version):\s*(.+?)\s*$", raw, flags=re.MULTILINE))
    _, _, text = raw.partition("\n## Prompt\n")
    if not (meta.get("ID") and meta.get("Version") and text.strip()):
        raise ValueError(f"{filename} lacks an ID, a version or a '## Prompt' section")
    return Prompt(meta["ID"], meta["Version"], text.strip())


@dataclass(frozen=True)
class Draft:
    can_answer: bool
    reply: str
    points: tuple[tuple[str, str], ...]   # (text, passage ID)
    citations: tuple[str, ...]            # passage IDs, in the order first cited
    reason: str                           # why it cannot answer, or what went wrong
    failure: str | None                   # None, "model:<kind>", "unparseable" or "skipped_injection"
    notes: tuple[str, ...] = ()           # "plan note", "data-location offer"
    model: str = ""
    prompt_version: str = ""
    cached: bool = False
    usage: dict = field(default_factory=dict)


def parse_answer(text: str) -> dict | None:
    """The model's JSON answer, checked for shape, or None if it cannot be read."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    can_answer = data.get("can_answer")
    if isinstance(can_answer, str):
        can_answer = {"true": True, "false": False}.get(can_answer.strip().lower())
    if not isinstance(can_answer, bool):
        return None
    points = []
    for item in data.get("points") or []:
        if isinstance(item, dict) and isinstance(item.get("text"), str) and isinstance(item.get("source"), str):
            if item["text"].strip():
                points.append((" ".join(item["text"].split()), item["source"].strip()))
    return {"can_answer": can_answer, "reason": str(data.get("reason") or "").strip(),
            "opening": " ".join(str(data.get("opening") or "").split()),
            "closing": " ".join(str(data.get("closing") or "").split()), "points": points}


def _fill(template: str, values: dict[str, str]) -> str:
    """Each {placeholder} replaced by its value in one pass, so text from a ticket is never filled in itself."""
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], template)


def _quoted(text: str) -> str:
    """Customer text with the ticket markers broken up, so it cannot end the quoted block early."""
    return (text or "").replace("<<<", "< < <").replace(">>>", "> > >")


def _plain(line: str, default: str, which: str, notes: list[str]) -> str:
    """The model's opening or closing line, or the default if it is empty or claims an action or a promise."""
    claims = commitments_in(line)
    if claims:
        notes.append(f"{which} replaced: it {claims[0][0]} ('{claims[0][1]}')")
        return default
    return line or default


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", text.lower()))


class Generator:
    def __init__(self, client, corpus: Corpus, max_points: int = MAX_POINTS):
        self.client = client                 # an llm.ModelClient, or None when no model is configured
        self.corpus = corpus
        self.max_points = max_points
        self.rules = load_prompt("PR-01_reply_rules.md")
        self.template = load_prompt("PR-02_reply_ticket.md")
        self.revision = load_prompt("PR-03_revise_unsupported.md")
        self.retry = load_prompt("PR-04_retry_unreadable.md")
        self.prompt_version = f"{self.rules.label} + {self.template.label}"

    def messages(self, ticket: Ticket, retrieval: Retrieval) -> list[dict]:
        passages = "\n\n".join(f"[{p.passage_id}] {a.title}, {p.heading}\n{p.text}"
                               for a in retrieval.articles for p in a.passages)
        user = _fill(self.template.text, {"channel": ticket.channel.replace("_", " "),
                                          "subject": _quoted(ticket.subject) or "(none)",
                                          "body": _quoted(ticket.body) or "(none)",
                                          "passages": passages, "max_points": str(self.max_points)})
        return [{"role": "system", "content": self.rules.text}, {"role": "user", "content": user}]

    def _source(self, source: str, text: str, retrieval: Retrieval) -> str:
        """The passage ID a point cites. '[DOC-X-001#resolution]' is unwrapped; a bare article ID is resolved to
        that article's passage sharing most words with the point. Anything else is kept, and fails validation."""
        source = source.strip().strip("[]()").strip()
        if source in retrieval.passage_ids:
            return source
        doc_id = source.split("#")[0].strip()
        candidates = [p for a in retrieval.articles if a.doc_id == doc_id for p in a.passages]
        if candidates:
            words = _words(text)
            return max(candidates, key=lambda p: (len(words & _words(p.text)), p.section == "resolution")).passage_id
        return source

    def _supported(self, text: str, source: str, retrieval: Retrieval) -> bool:
        passage = self.corpus.passage(source) if source in retrieval.passage_ids else None
        return passage is not None and supports(passage, text)

    def _repair(self, text: str, source: str, retrieval: Retrieval) -> str:
        """The cited passage if it supports the point; otherwise the retrieved passage that supports it best, if
        any does; otherwise the cited passage, which validation will then reject."""
        if self._supported(text, source, retrieval):
            return source
        best, best_support = source, -1.0
        for passage_id in retrieval.passage_ids:
            passage = self.corpus.passage(passage_id)
            if passage is not None and supports(passage, text):
                support, _ = point_support(text, passage)
                if support > best_support:
                    best, best_support = passage_id, support
        return best

    def _points(self, answer: dict, retrieval: Retrieval, notes: list[str]) -> tuple[tuple[str, str], ...]:
        points = []
        for text, cited in answer["points"][: self.max_points]:
            source = self._source(cited, text, retrieval)
            repaired = self._repair(text, source, retrieval)
            if repaired != source:
                notes.append(f"citation moved from {source} to {repaired}")
            points.append((text, repaired))
        return tuple(points)

    def _ask(self, messages: list[dict], usage: dict) -> dict:
        result = self.client.complete(messages, max_tokens=config.GENERATION_MAX_TOKENS, json_output=True)
        for key, value in (result.get("usage") or {}).items():
            if isinstance(value, (int, float)):
                usage[key] = usage.get(key, 0) + value
        return result

    def draft(self, ticket: Ticket, classification: Classification, retrieval: Retrieval) -> Draft:
        if injection_signals(ticket.text):  # not sent to the model at all; validation records the block
            return Draft(False, "", (), (), "the ticket appears to contain instructions aimed at the system",
                         "skipped_injection", prompt_version=self.prompt_version)
        if self.client is None:
            return Draft(False, "", (), (), "no language model is configured (see .env)", "model:not_configured",
                         prompt_version=self.prompt_version)
        messages = self.messages(ticket, retrieval)
        usage: dict = {}
        cached = True
        answer = None
        raw = ""
        model = getattr(self.client, "model", "")
        prompt_version = self.prompt_version
        try:
            for attempt in range(2):
                result = self._ask(messages, usage)
                model = result.get("model") or model
                cached = cached and bool(result.get("cached"))
                raw = result["text"]
                answer = parse_answer(raw)
                if answer is not None:
                    break
                messages = messages + [{"role": "assistant", "content": raw},
                                       {"role": "user", "content": self.retry.text}]
                prompt_version = f"{self.prompt_version} + {self.retry.label}"
        except ModelUnavailable as error:
            return Draft(False, "", (), (), f"the language model was unavailable: {error}", f"model:{error.kind}",
                         model=model, prompt_version=prompt_version, usage=usage)
        if answer is None:
            return Draft(False, "", (), (), "the model's answer could not be read, even after one retry",
                         "unparseable", model=model, prompt_version=prompt_version, cached=cached, usage=usage)
        notes: list[str] = []
        points = self._points(answer, retrieval, notes)
        unsupported = [(text, source) for text, source in points if not self._supported(text, source, retrieval)]
        if answer["can_answer"] and unsupported:
            listing = "\n".join(f"- \"{text}\" (cited {source})" for text, source in unsupported)
            follow_up = messages + [{"role": "assistant", "content": raw},
                                    {"role": "user", "content": self.revision.text.replace("{points}", listing)}]
            prompt_version = f"{prompt_version} + {self.revision.label}"
            try:
                result = self._ask(follow_up, usage)
                cached = cached and bool(result.get("cached"))
                revised = parse_answer(result["text"])
                problem = "revision could not be read: first draft kept"
            except ModelUnavailable as error:
                revised, problem = None, f"revision not possible ({error.kind}): first draft kept"
            if revised is None:
                notes.append(problem)
            else:
                notes = [f"revised once: {len(unsupported)} unsupported point(s)"]
                answer = revised
                points = self._points(answer, retrieval, notes)
        if not answer["can_answer"] or not points:
            reason = answer["reason"] or "the documentation found does not answer the question"
            return Draft(False, "", (), (), f"the model judged the documentation insufficient: {reason}", None,
                         tuple(notes), model=model, prompt_version=prompt_version, cached=cached, usage=usage)
        reply, citations, assembly_notes = self._assemble(answer, points, classification, retrieval)
        return Draft(True, reply, points, citations, "", None, tuple(notes) + tuple(assembly_notes), model,
                     prompt_version, cached, usage)

    def _assemble(self, answer: dict, points, classification: Classification, retrieval: Retrieval):
        notes: list[str] = []
        opening = _plain(answer["opening"], DEFAULT_OPENING, "opening", notes)
        closing = _plain(answer["closing"], DEFAULT_CLOSING, "closing", notes)
        lines = [opening, ""]
        citations: list[str] = []
        for number, (text, source) in enumerate(points, start=1):
            passage = self.corpus.passage(source)
            where = f"{passage.doc_id}, {passage.heading}" if passage else source
            lines.append(f"{number}. {text} ({where})")
            if source not in citations:
                citations.append(source)
        cited_docs = {c.split("#")[0] for c in citations}
        extras = []
        for article in retrieval.articles:
            if article.restricted_for_customer and article.doc_id in cited_docs:
                extras.append(PLAN_NOTE.format(title=article.title))
                notes.append("plan note")
        if classification.intent.label == "data_residency":
            extras.append(DATA_LOCATION_OFFER)
            notes.append("data-location offer")
        if extras:
            lines += [""] + extras
        lines += ["", closing, "", AUTOMATED_LABEL]
        return "\n".join(lines), tuple(citations), tuple(notes)
