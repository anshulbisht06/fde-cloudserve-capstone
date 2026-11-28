"""Retrieval (FR-03, FR-04, FR-13; acceptance criterion A4), using the stand-in embedder from conftest.py."""
import json

import pytest

from src.corpus import load_corpus
from src.index import SearchIndex, SearchIndexError
from src.ingest import normalise
from src.retrieve import Retriever

SAML = ("We are setting up SAML single sign-on with our identity provider and users are bounced back to an "
        "error page after authenticating")


@pytest.fixture
def corpus():
    return load_corpus()


@pytest.fixture
def retriever(tmp_path, corpus, fake_embedder):
    index = SearchIndex(corpus, fake_embedder, tmp_path)
    index.ensure_built()
    return Retriever(corpus, index, min_similarity=0.2, k=5, max_articles=2)


def ticket(body: str, tier: str = "standard", subject: str = ""):
    return normalise({"ticket_id": "R1", "channel": "email", "subject": subject, "body": body,
                      "customer_tier": tier})


def test_a_relevant_ticket_finds_its_article_with_every_section(retriever, corpus):
    result = retriever.retrieve(ticket("The deployment reaches running and then rolls back; logs show "
                                       "repeated health check timeouts"))
    assert result.found and result.articles[0].doc_id == "DOC-DEPLOY-001"
    top = result.articles[0]
    assert [p.section for p in top.passages] == ["symptoms", "causes", "resolution", "notes"]
    assert any(p.similarity is not None for p in top.passages)
    assert result.passage_ids <= {p.passage_id for p in corpus.passages}
    assert len(result.articles) <= 2 and result.best_similarity == top.score


def test_unrelated_text_returns_nothing_rather_than_noise(retriever):
    result = retriever.retrieve(ticket("Recipe for chocolate cake with vanilla icing please"))
    assert not result.found and result.passage_ids == set()
    assert result.reason.startswith("no article is similar enough")


@pytest.mark.parametrize("tier,marked", [("standard", True), ("unknown", True), ("business", False),
                                         ("enterprise", False)])
def test_plan_restricted_articles_are_kept_but_marked(retriever, tier, marked):
    result = retriever.retrieve(ticket(SAML, tier=tier))
    saml = next(a for a in result.articles if a.doc_id == "DOC-AUTH-003")
    assert saml.restricted_for_customer is marked


def test_a_ticket_without_text_finds_nothing(retriever):
    result = retriever.retrieve(normalise({"ticket_id": "R2", "channel": "chat", "body": ""}))
    assert not result.found and result.reason == "the ticket has no text to search with"


def test_a_search_failure_is_reported_not_raised(corpus, fake_embedder, tmp_path):
    class BrokenIndex(SearchIndex):
        def search_many(self, texts, k):
            raise SearchIndexError("index files are missing")

    result = Retriever(corpus, BrokenIndex(corpus, fake_embedder, tmp_path)).retrieve(ticket(SAML))
    assert not result.found and result.reason == "search unavailable: index files are missing"


def test_results_are_repeatable_and_serialisable(retriever):
    first = retriever.retrieve(ticket(SAML, subject="SSO problem"))
    assert first == retriever.retrieve(ticket(SAML, subject="SSO problem"))
    assert json.loads(json.dumps(first.to_dict()))["found"] is True
