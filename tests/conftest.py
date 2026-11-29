"""Shared test helpers. Nothing here touches the network or the real embedding model."""
import hashlib
import math
import re

import pytest


class FakeEmbedder:
    """A stand-in for the real model: word counts hashed into 256 dimensions, normalised to length 1.
    Texts that share words point in similar directions, which is enough to test the index plumbing."""

    name = "fake-hash-256"

    def __init__(self):
        self.calls = 0

    def __call__(self, texts):
        self.calls += 1
        vectors = []
        for text in texts:
            vector = [0.0] * 256
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1.0
            norm = math.sqrt(sum(x * x for x in vector)) or 1.0
            vectors.append([x / norm for x in vector])
        return vectors


@pytest.fixture
def fake_embedder():
    return FakeEmbedder()


class FakeModelClient:
    """Stands in for the language model: answers with the first two sentences of the first resolution passage it
    was given, citing it, in the JSON shape PR-01 asks for. Counts calls like the real client."""

    model = "fake-model"

    def __init__(self, can_answer=True, text_override=None):
        self.can_answer = can_answer
        self.text_override = text_override
        self.calls = 0
        self.stats = {"requests": 0}

    def complete(self, messages, *, max_tokens, json_output=False):
        import json as _json
        self.calls += 1
        self.stats["requests"] += 1
        if self.text_override is not None:
            return {"text": self.text_override, "model": self.model, "usage": {"total_tokens": 10}, "cached": False}
        user = messages[1]["content"]  # the ticket and its passages (PR-02), whatever follow-ups came after
        blocks = re.findall(r"^\[([A-Z0-9-]+#\w+)\][^\n]*\n(.*?)(?=\n\n\[|\n\nReply with)", user, re.M | re.S)
        chosen = next(((pid, text) for pid, text in blocks if pid.endswith("#resolution")), blocks[0] if blocks else None)
        if not self.can_answer or chosen is None:
            body = {"can_answer": False, "reason": "the passages do not cover this", "points": []}
        else:
            steps = [s.strip(" -0123456789.") for s in re.split(r"\n+", chosen[1]) if len(s.strip(" -0123456789.")) > 15]
            body = {"can_answer": True, "reason": "", "opening": "Sorry about the trouble with this.",
                    "points": [{"text": s, "source": chosen[0]} for s in steps[:2]],
                    "closing": "If this does not solve it, reply and we will look further."}
        return {"text": _json.dumps(body), "model": self.model, "usage": {"total_tokens": 100}, "cached": False}


class FailingModelClient:
    """A model provider that cannot be reached, as when it is disconnected during a run (A11)."""

    model = "unreachable-model"

    def __init__(self):
        self.calls = 0
        self.stats = {"failures": 0}

    def complete(self, messages, *, max_tokens, json_output=False):
        from src.llm import ModelUnavailable
        self.calls += 1
        self.stats["failures"] += 1
        raise ModelUnavailable("unreachable", "the model provider could not be reached")


@pytest.fixture
def fake_model():
    return FakeModelClient()
