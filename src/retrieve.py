"""Retrieval (FR-03, FR-04; acceptance criterion A4): the articles worth answering from, or nothing.

1. Search the index with the ticket's subject and body for the nearest passages.
2. Group them by article; an article scores as its best passage.
3. Keep articles whose score reaches RETRIEVAL_MIN_SIMILARITY, chosen from the development data, so a question
   no article covers returns nothing rather than noise.
4. Return the best RETRIEVAL_MAX_ARTICLES articles, each with all four of its passages (so the reply can draw on
   the whole resolution), marking which passages matched and how closely.

Plan-restricted articles are not removed. The supplied labels and the senior agents' reference answers use them
for standard-plan customers too, and customer records are unreliable. Instead the article is marked
restricted_for_customer, and the reply must say the feature belongs to the Business and Enterprise plans
(decision D-009, a change to FR-04).

A search failure never stops a run: the result says nothing was found and why (FR-13).
"""
from __future__ import annotations

from dataclasses import dataclass

from src import config
from src.classify import ticket_text
from src.corpus import Corpus
from src.index import SearchIndex, SearchIndexError
from src.ingest import Ticket


@dataclass(frozen=True)
class RetrievedPassage:
    passage_id: str
    section: str
    heading: str
    text: str
    similarity: float | None  # None when the passage came with its article rather than matching directly


@dataclass(frozen=True)
class RetrievedArticle:
    doc_id: str
    title: str
    score: float                       # similarity of its best-matching passage
    restricted_for_customer: bool      # a Business and Enterprise article, and the customer is not on those plans
    passages: tuple[RetrievedPassage, ...]


@dataclass(frozen=True)
class Retrieval:
    articles: tuple[RetrievedArticle, ...]
    best_similarity: float | None
    threshold: float
    reason: str

    @property
    def found(self) -> bool:
        return bool(self.articles)

    @property
    def passage_ids(self) -> set[str]:
        """Every passage handed on to the reply; citations must come from this set (A6)."""
        return {p.passage_id for a in self.articles for p in a.passages}

    def to_dict(self) -> dict:
        return {
            "found": self.found, "reason": self.reason, "threshold": self.threshold,
            "best_similarity": self.best_similarity,
            "articles": [{"doc_id": a.doc_id, "title": a.title, "score": a.score,
                          "restricted_for_customer": a.restricted_for_customer,
                          "matched": {p.passage_id: p.similarity for p in a.passages if p.similarity is not None}}
                         for a in self.articles],
        }


class Retriever:
    def __init__(self, corpus: Corpus, index: SearchIndex, min_similarity: float | None = None,
                 k: int | None = None, max_articles: int | None = None):
        self.corpus = corpus
        self.index = index
        self.min_similarity = config.RETRIEVAL_MIN_SIMILARITY if min_similarity is None else min_similarity
        self.k = k or config.RETRIEVAL_TOP_K
        self.max_articles = max_articles or config.RETRIEVAL_MAX_ARTICLES

    def retrieve_many(self, tickets: list[Ticket]) -> list[Retrieval]:
        texts = [ticket_text(t) for t in tickets]
        try:
            all_hits = self.index.search_many(texts, self.k)
        except SearchIndexError as error:
            return [Retrieval((), None, self.min_similarity, f"search unavailable: {error}") for _ in tickets]
        return [self._assemble(ticket, text, hits) for ticket, text, hits in zip(tickets, texts, all_hits)]

    def retrieve(self, ticket: Ticket) -> Retrieval:
        return self.retrieve_many([ticket])[0]

    def _assemble(self, ticket: Ticket, text: str, hits) -> Retrieval:
        if not text:
            return Retrieval((), None, self.min_similarity, "the ticket has no text to search with")
        if not hits:
            return Retrieval((), None, self.min_similarity, "the search returned no passages")
        best_by_doc: dict[str, float] = {}
        matched: dict[str, float] = {}
        for hit in hits:
            matched[hit.passage_id] = hit.similarity
            best_by_doc[hit.doc_id] = max(best_by_doc.get(hit.doc_id, -1.0), hit.similarity)
        best = max(best_by_doc.values())
        ranked = sorted(best_by_doc.items(), key=lambda pair: (-pair[1], pair[0]))
        kept = [(doc_id, score) for doc_id, score in ranked if score >= self.min_similarity][: self.max_articles]
        if not kept:
            return Retrieval((), best, self.min_similarity,
                             f"no article is similar enough (best {best:.3f}, needs {self.min_similarity:.3f})")
        articles = []
        for doc_id, score in kept:
            article = self.corpus.article(doc_id)
            passages = tuple(RetrievedPassage(p.passage_id, p.section, p.heading, p.text, matched.get(p.passage_id))
                             for p in self.corpus.passages_of(doc_id))
            articles.append(RetrievedArticle(doc_id, article.title, score,
                                             not article.allowed_for(ticket.customer_tier), passages))
        names = ", ".join(f"{a.doc_id} ({a.score:.3f})" for a in articles)
        return Retrieval(tuple(articles), best, self.min_similarity, f"found {names}")
