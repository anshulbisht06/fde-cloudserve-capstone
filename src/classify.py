"""Classification (FR-02, acceptance criterion A3): intent and urgency, each with a confidence between 0 and 1
and the alternatives considered.

Intent. Subject and body become TF-IDF features, word pairs plus character fragments (so typos and non-fluent
phrasing still match), and a linear support vector machine trained on the development tickets scores all 22
intents. On texts held out from training it is right about 95% of the time (docs/build/classifier_evaluation.md).
A support vector machine gives scores, not probabilities, so the scores are turned into probabilities with a
softmax whose temperature is fitted on held-out texts during training. That makes the confidence mean what it
says: tickets scored at 0.9 are right about 90% of the time, which the routing threshold relies on (NFR-03).

Urgency. The supplied urgency labels do not follow from the text: 67 of the 78 texts that appear more than once
carry different urgencies on different copies, and no text model beat simply taking the most common urgency for
the intent. So that is what the system does, with that urgency's share of the intent as its confidence. The
urgency words a customer used are reported separately (urgency_cues) for routing and queue ordering
(decision D-008).

Labels are read only from Ticket.gold, and only here, when training.
"""
from __future__ import annotations

import hashlib
import re
import warnings
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline, make_union
from sklearn.svm import LinearSVC

from src import config
from src.ingest import Ticket, load_tickets

UNCLEAR = "unclear_request"
URGENCY_LEVELS = ("low", "medium", "high")
# Words customers use when something is urgent, grouped so one idea counts once
URGENCY_CUES = {
    "urgent": r"\burgent(ly)?\b|\basap\b|\bimmediately\b|\bemergency\b|\bcritical\b",
    "outage": r"\boutage\b|\bis down\b|\bwent down\b|\bnot responding\b|\bunavailable\b",
    "production": r"\bproduction\b|\bprod\b|\blive (site|service|traffic)\b",
    "everyone": r"\ball (our )?(users|customers)\b|\beveryone\b|\bentire\b|\bwhole team\b",
    "money": r"\blosing (money|revenue|customers)\b|\brevenue\b",
}
_CUES = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in URGENCY_CUES.items()}
_TEMPERATURES = np.geomspace(0.01, 5.0, 120)


@dataclass(frozen=True)
class Prediction:
    label: str
    confidence: float                              # probability of the label, 0 to 1
    alternatives: tuple[tuple[str, float], ...]    # the next most likely labels, with probabilities

    def to_dict(self) -> dict:
        return {"label": self.label, "confidence": self.confidence,
                "alternatives": [{"label": l, "confidence": c} for l, c in self.alternatives]}


@dataclass(frozen=True)
class Classification:
    intent: Prediction
    urgency: Prediction
    urgency_cues: tuple[str, ...]  # urgency signals found in the text, such as 'outage' or 'production'
    model_version: str

    def to_dict(self) -> dict:
        return {"intent": self.intent.to_dict(), "urgency": self.urgency.to_dict(),
                "urgency_cues": list(self.urgency_cues), "model_version": self.model_version}


def ticket_text(ticket: Ticket) -> str:
    """Subject and body together: on held-out texts this beat the body alone (92% against 80%)."""
    return f"{ticket.subject}\n{ticket.body}".strip()


def urgency_cues(text: str) -> tuple[str, ...]:
    return tuple(name for name, pattern in _CUES.items() if pattern.search(text))


def _ranked(classes, probabilities, keep: int = 3) -> Prediction:
    order = sorted(zip(classes, probabilities), key=lambda pair: (-pair[1], pair[0]))
    (label, top), rest = order[0], order[1:keep + 1]
    return Prediction(str(label), round(float(top), 4), tuple((str(l), round(float(p), 4)) for l, p in rest))


def _new_intent_model():
    return make_pipeline(
        make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                   TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2)),
        LinearSVC(C=1.0),
    )


def _scores(model, texts, classes) -> np.ndarray:
    """Decision scores laid out in the order of `classes`; intents the model never saw score very low."""
    raw = np.asarray(model.decision_function(texts), dtype=float)
    if raw.ndim == 1:  # a model trained on two intents returns one column
        raw = np.column_stack([-raw, raw])
    out = np.full((len(texts), len(classes)), raw.min() - 10.0)
    position = {c: i for i, c in enumerate(classes)}
    for j, c in enumerate(model.classes_):
        out[:, position[c]] = raw[:, j]
    return out


def _softmax(scores: np.ndarray, temperature: float) -> np.ndarray:
    z = scores / temperature
    z -= z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def _fit_temperature(texts: list[str], intents: list[str], groups: list[str], classes: list[str]) -> float:
    """The temperature that makes held-out probabilities most honest (lowest log loss), from grouped folds."""
    n_groups = len(set(groups))
    if n_groups < 2:
        return 1.0
    folds = GroupKFold(n_splits=min(5, n_groups))
    held_out = np.zeros((len(texts), len(classes)))
    texts_a, intents_a = np.array(texts, dtype=object), np.array(intents, dtype=object)
    for train_idx, test_idx in folds.split(texts_a, intents_a, groups):
        if len(set(intents_a[train_idx])) < 2:
            return 1.0
        model = _new_intent_model().fit(list(texts_a[train_idx]), list(intents_a[train_idx]))
        held_out[test_idx] = _scores(model, list(texts_a[test_idx]), classes)
    truth = np.array([classes.index(i) for i in intents])
    losses = [-np.mean(np.log(_softmax(held_out, t)[np.arange(len(truth)), truth] + 1e-12)) for t in _TEMPERATURES]
    return float(_TEMPERATURES[int(np.argmin(losses))])


class TicketClassifier:
    def __init__(self, intent_model, classes: list[str], temperature: float,
                 urgency_by_intent: dict[str, Counter], version: str):
        self._intent = intent_model
        self._classes = classes
        self.temperature = temperature
        self._urgency_by_intent = urgency_by_intent
        self.version = version

    @classmethod
    def train(cls, tickets: list[Ticket]) -> "TicketClassifier":
        labelled = [t for t in tickets if t.gold and t.has_text]
        intents = [t.gold["labels"]["intent"] for t in labelled]
        if len(set(intents)) < 2:
            raise ValueError("need labelled tickets from at least two intents to train on")
        texts = [ticket_text(t) for t in labelled]
        classes = sorted(set(intents))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            temperature = _fit_temperature(texts, intents, [t.body for t in labelled], classes)
            intent_model = _new_intent_model().fit(texts, intents)
        urgency_by_intent: dict[str, Counter] = {}
        for t, intent in zip(labelled, intents):
            urgency_by_intent.setdefault(intent, Counter())[t.gold["labels"]["urgency"]] += 1
        digest = hashlib.sha256("\n".join(f"{t.ticket_id}|{x}|{i}" for t, x, i in
                                          zip(labelled, texts, intents)).encode()).hexdigest()[:10]
        return cls(intent_model, classes, temperature, urgency_by_intent,
                   f"tfidf-svm-{digest}-t{temperature:.3f}")

    def _urgency(self, intent: str) -> Prediction:
        counts = self._urgency_by_intent.get(intent) or sum(self._urgency_by_intent.values(), Counter())
        total = sum(counts.values()) + len(URGENCY_LEVELS)  # add-one smoothing
        return _ranked(URGENCY_LEVELS, [(counts[u] + 1) / total for u in URGENCY_LEVELS])

    def classify_many(self, tickets: list[Ticket]) -> list[Classification]:
        results: list[Classification | None] = [None] * len(tickets)
        with_text = [i for i, t in enumerate(tickets) if t.has_text]
        if with_text:
            texts = [ticket_text(tickets[i]) for i in with_text]
            probabilities = _softmax(_scores(self._intent, texts, self._classes), self.temperature)
            for slot, text, row in zip(with_text, texts, probabilities):
                intent = _ranked(self._classes, row)
                results[slot] = Classification(intent, self._urgency(intent.label), urgency_cues(text), self.version)
        for i, ticket in enumerate(tickets):
            if results[i] is None:  # nothing to read: say so rather than guess
                results[i] = Classification(Prediction(UNCLEAR, 0.0, ()), Prediction("medium", 0.0, ()), (),
                                            self.version)
        return results

    def classify(self, ticket: Ticket) -> Classification:
        return self.classify_many([ticket])[0]


@lru_cache(maxsize=1)
def default_classifier() -> TicketClassifier:
    """Trained on the development tickets each time the program starts (a few seconds)."""
    return TicketClassifier.train(load_tickets(config.DATA_DIR / "development_tickets.json"))
