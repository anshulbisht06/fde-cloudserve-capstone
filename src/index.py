"""The search index: every passage's embedding, kept in a persistent Chroma collection (FR-03).

The same model (all-MiniLM-L6-v2, run by ONNX Runtime on the CPU) embeds the passages and the customer's
question, so they can be compared by cosine similarity. Chroma stores the vectors on disk at CHROMA_PATH and
returns the nearest passages.

The collection records a fingerprint of the passages and the model. ensure_built() reuses the stored index
when the fingerprint matches and rebuilds it when anything changed, so a fresh checkout builds its index on
first use and a stale one is never searched.

Deciding which results are relevant enough to use (the threshold) and which the customer's plan allows is
retrieval's job (src/retrieve.py); this module only finds the nearest passages.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from src import config
from src.corpus import Corpus

COLLECTION_NAME = "cloudserve_articles"
SUPPORTED_MODEL = "all-MiniLM-L6-v2"

logging.getLogger("chromadb").setLevel(logging.WARNING)


class SearchIndexError(RuntimeError):
    """The index cannot be built or searched. The message says why; the pipeline escalates instead."""


class Embedder:
    """all-MiniLM-L6-v2 through Chroma's built-in ONNX runtime (decision D-002). The model files (about
    80 MB) download on first use to ~/.cache/chroma/onnx_models and are checked against a known hash."""

    name = SUPPORTED_MODEL

    def __init__(self) -> None:
        if config.EMBEDDING_MODEL != SUPPORTED_MODEL:
            raise config.ConfigError(f"EMBEDDING_MODEL must be {SUPPORTED_MODEL!r}, the only model this "
                                     f"system is built and tested with, not {config.EMBEDDING_MODEL!r}.")
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        # CPU only: the same input always gives the same vector, which keeps routing repeatable (A5)
        self._model = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])

    def __call__(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            vectors = self._model(list(texts))
        except Exception as error:  # first-use download or model loading failed
            raise SearchIndexError(f"the embedding model could not run: {error}") from error
        return [[float(x) for x in vector] for vector in vectors]


@dataclass(frozen=True)
class Hit:
    passage_id: str
    doc_id: str
    section: str
    similarity: float  # cosine similarity: 1.0 means the same direction, 0 means unrelated


class SearchIndex:
    def __init__(self, corpus: Corpus, embedder: Callable[[Sequence[str]], list[list[float]]] | None = None,
                 path: str | Path | None = None):
        self.corpus = corpus
        self.embedder = embedder or Embedder()
        self.path = Path(path or config.CHROMA_PATH)
        self.fingerprint = f"{getattr(self.embedder, 'name', 'unnamed')}:{corpus.fingerprint()}"
        self._collection = None

    def _client(self):
        import chromadb
        from chromadb.config import Settings

        self.path.mkdir(parents=True, exist_ok=True)
        return chromadb.PersistentClient(path=str(self.path), settings=Settings(anonymized_telemetry=False))

    def ensure_built(self) -> dict:
        """Reuse the stored index if it matches the corpus and model; otherwise rebuild it."""
        try:
            client = self._client()
            existing = {getattr(c, "name", c) for c in client.list_collections()}
            if COLLECTION_NAME in existing:
                collection = client.get_collection(COLLECTION_NAME, embedding_function=None)
                if (collection.metadata or {}).get("fingerprint") == self.fingerprint \
                        and collection.count() == len(self.corpus.passages):
                    self._collection = collection
                    return {"rebuilt": False, "passages": collection.count(), "fingerprint": self.fingerprint}
                client.delete_collection(COLLECTION_NAME)
            collection = client.create_collection(
                COLLECTION_NAME, embedding_function=None, metadata={"fingerprint": self.fingerprint},
                # cosine similarity; ef values above the passage count make the search effectively exact
                configuration={"hnsw": {"space": "cosine", "ef_construction": 200, "ef_search": 200}},
            )
            passages = self.corpus.passages
            collection.add(
                ids=[p.passage_id for p in passages],
                embeddings=self.embedder([p.embedding_text for p in passages]),
                documents=[p.text for p in passages],
                metadatas=[{"doc_id": p.doc_id, "section": p.section, "restricted": p.restricted}
                           for p in passages],
            )
        except SearchIndexError:
            raise
        except Exception as error:
            raise SearchIndexError(f"the search index at {self.path} could not be built: {error}") from error
        self._collection = collection
        return {"rebuilt": True, "passages": collection.count(), "fingerprint": self.fingerprint}

    def search_many(self, texts: Sequence[str], k: int) -> list[list[Hit]]:
        """The k nearest passages for each text, most similar first. Empty texts get no results."""
        if self._collection is None:
            self.ensure_built()
        k = max(1, min(int(k), len(self.corpus.passages)))
        results: list[list[Hit]] = [[] for _ in texts]
        wanted = [i for i, text in enumerate(texts) if text and text.strip()]
        if not wanted:
            return results
        try:
            vectors = self.embedder([texts[i] for i in wanted])
            found = self._collection.query(query_embeddings=vectors, n_results=k,
                                           include=["distances", "metadatas"])
        except SearchIndexError:
            raise
        except Exception as error:
            raise SearchIndexError(f"search failed: {error}") from error
        for slot, ids, distances, metadatas in zip(wanted, found["ids"], found["distances"], found["metadatas"]):
            hits = [Hit(pid, meta["doc_id"], meta["section"], round(1.0 - float(dist), 4))
                    for pid, dist, meta in zip(ids, distances, metadatas)]
            hits.sort(key=lambda h: (-h.similarity, h.passage_id))  # ties broken by ID: same input, same order
            results[slot] = hits
        return results

    def search(self, text: str, k: int = config.RETRIEVAL_TOP_K) -> list[Hit]:
        return self.search_many([text], k)[0]
