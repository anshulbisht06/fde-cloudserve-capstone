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
