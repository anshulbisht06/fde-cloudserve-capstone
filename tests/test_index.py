"""The search index stores every passage, finds near ones, and rebuilds only when something changed.
Uses the stand-in embedder from conftest.py, so no model download is needed."""
import pytest

from src import config
from src.corpus import Corpus, load_corpus
from src.index import Embedder, SearchIndex


@pytest.fixture
def corpus():
    return load_corpus()


def test_index_holds_every_passage_and_hits_resolve(tmp_path, corpus, fake_embedder):
    index = SearchIndex(corpus, fake_embedder, tmp_path)
    stats = index.ensure_built()
    assert stats["rebuilt"] and stats["passages"] == 116
    hits = index.search("deployment rolls back after repeated health check timeouts", k=5)
    assert len(hits) == 5 and hits[0].doc_id == "DOC-DEPLOY-001"
    assert all(corpus.passage(h.passage_id) for h in hits)
    assert [h.similarity for h in hits] == sorted((h.similarity for h in hits), reverse=True)
    assert all(-1.0 <= h.similarity <= 1.0 for h in hits)


def test_existing_index_is_reused_without_re_embedding(tmp_path, corpus, fake_embedder):
    SearchIndex(corpus, fake_embedder, tmp_path).ensure_built()
    again = type(fake_embedder)()
    stats = SearchIndex(corpus, again, tmp_path).ensure_built()
    assert not stats["rebuilt"] and again.calls == 0


def test_changed_articles_trigger_a_rebuild(tmp_path, corpus, fake_embedder):
    SearchIndex(corpus, fake_embedder, tmp_path).ensure_built()
    smaller = Corpus([a for d, a in corpus.articles.items() if d != "DOC-AUTH-001"])
    index = SearchIndex(smaller, fake_embedder, tmp_path)
    stats = index.ensure_built()
    assert stats["rebuilt"] and stats["passages"] == 112
    assert all(h.doc_id != "DOC-AUTH-001" for h in index.search("invalid credentials login", k=10))


def test_a_different_model_triggers_a_rebuild(tmp_path, corpus, fake_embedder):
    SearchIndex(corpus, fake_embedder, tmp_path).ensure_built()
    other = type(fake_embedder)()
    other.name = "another-model"
    assert SearchIndex(corpus, other, tmp_path).ensure_built()["rebuilt"]


def test_search_is_repeatable_and_batches_match_single_queries(tmp_path, corpus, fake_embedder):
    index = SearchIndex(corpus, fake_embedder, tmp_path)
    questions = ["how do I rotate an api key", "invoice higher than expected", ""]
    batch = index.search_many(questions, k=3)
    assert batch == index.search_many(questions, k=3)
    assert batch[0] == index.search(questions[0], k=3)
    assert batch[2] == []  # empty text: nothing to search for


def test_only_the_tested_embedding_model_is_accepted(monkeypatch):
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "some-other-model")
    with pytest.raises(config.ConfigError, match="EMBEDDING_MODEL"):
        Embedder()
