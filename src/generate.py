"""Generation (FR-07; acceptance criterion A6): a first reply drawn only from the retrieved passages.

The model is asked (prompts PR-01 and PR-02 in prompts/build/) for JSON: an opening line, a list of points each
naming the passage it comes from, and a closing line, or can_answer false with the reason. Code then assembles
the reply, so these are always present and the model cannot drop them:

- each point with its source, such as "(DOC-AUTH-001, Resolution)";
- a plan note when a Business and Enterprise article is used for a customer not on those plans (D-009);
- for data-location questions, an offer of written confirmation from a specialist (D-012);
- a last line saying the reply was written automatically and how to reach a person.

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
from src.validate import injection_signals

PROMPTS_DIR = config.ROOT / "prompts" / "build"
MAX_POINTS = 6
AUTOMATED_LABEL = ("This reply was written automatically from CloudServe's documentation. Reply to this message "
                   "and a person will pick it up.")
DATA_LOCATION_OFFER = ("If you need this confirmed in writing, for a contract or an audit, reply to this message "
                       "and a specialist will confirm it.")
PLAN_NOTE = ("Note: {title} is part of the Business and Enterprise plans. If your account is on another plan, "
             "reply and we will check what is available to you.")
RETRY_MESSAGE = ("That was not a single JSON object in the required shape. Reply again with only the JSON object, "
                 "nothing before or after it.")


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


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", text.lower()))


class Generator:
    def __init__(self, client, corpus: Corpus, max_points: int = MAX_POINTS):
        self.client = client                 # an llm.ModelClient, or None when no model is configured
        self.corpus = corpus
        self.max_points = max_points
        self.rules = load_prompt("PR-01_reply_rules.md")
        self.template = load_prompt("PR-02_reply_ticket.md")
        self.prompt_version = f"{self.rules.label} + {self.template.label}"

    def messages(self, ticket: Ticket, retrieval: Retrieval) -> list[dict]:
        passages = "\n\n".join(f"[{p.passage_id}] {a.title}, {p.heading}\n{p.text}"
                               for a in retrieval.articles for p in a.passages)
        user = (self.template.text.replace("{channel}", ticket.channel.replace("_", " "))
                .replace("{subject}", ticket.subject or "(none)").replace("{body}", ticket.body or "(none)")
                .replace("{passages}", passages).replace("{max_points}", str(self.max_points)))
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
        model = getattr(self.client, "model", "")
        try:
            for attempt in range(2):
                result = self.client.complete(messages, max_tokens=config.GENERATION_MAX_TOKENS, json_output=True)
                model = result.get("model") or model
                cached = cached and bool(result.get("cached"))
                for key, value in (result.get("usage") or {}).items():
                    if isinstance(value, (int, float)):
                        usage[key] = usage.get(key, 0) + value
                answer = parse_answer(result["text"])
                if answer is not None:
                    break
                messages = messages + [{"role": "assistant", "content": result["text"]},
                                       {"role": "user", "content": RETRY_MESSAGE}]
        except ModelUnavailable as error:
            return Draft(False, "", (), (), f"the language model was unavailable: {error}", f"model:{error.kind}",
                         model=model, prompt_version=self.prompt_version, usage=usage)
        if answer is None:
            return Draft(False, "", (), (), "the model's answer could not be read, even after one retry",
                         "unparseable", model=model, prompt_version=self.prompt_version, cached=cached, usage=usage)
        points = tuple((text, self._source(source, text, retrieval))
                       for text, source in answer["points"][: self.max_points])
        if not answer["can_answer"] or not points:
            reason = answer["reason"] or "the documentation found does not answer the question"
            return Draft(False, "", (), (), f"the model judged the documentation insufficient: {reason}", None,
                         model=model, prompt_version=self.prompt_version, cached=cached, usage=usage)
        reply, citations, notes = self._assemble(answer, points, classification, retrieval)
        return Draft(True, reply, points, citations, "", None, notes, model, self.prompt_version, cached, usage)

    def _assemble(self, answer: dict, points, classification: Classification, retrieval: Retrieval):
        lines = [answer["opening"] or "Thank you for getting in touch.", ""]
        citations: list[str] = []
        for number, (text, source) in enumerate(points, start=1):
            passage = self.corpus.passage(source)
            where = f"{passage.doc_id}, {passage.heading}" if passage else source
            lines.append(f"{number}. {text} ({where})")
            if source not in citations:
                citations.append(source)
        notes = []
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
        lines += ["", answer["closing"] or "If this does not solve the problem, reply and we will look further.",
                  "", AUTOMATED_LABEL]
        return "\n".join(lines), tuple(citations), tuple(notes)
