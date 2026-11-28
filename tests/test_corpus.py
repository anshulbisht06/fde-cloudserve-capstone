"""The knowledge base splits into citable passages without cutting a resolution in half (FR-03, FR-04)."""
import re

from src.corpus import Article, Corpus, load_corpus, split_into_passages

RESTRICTED = {"DOC-AUTH-003", "DOC-DATA-003", "DOC-SEC-003", "DOC-INT-002"}


def article(content: str, doc_id: str = "DOC-T-001", applies_to: str = "All plans") -> Article:
    return Article(doc_id, "Test title", "test", applies_to, content, (), 0)


def test_every_article_becomes_four_section_passages():
    corpus = load_corpus()
    assert len(corpus.articles) == 29 and len(corpus.passages) == 116
    for doc_id in corpus.articles:
        assert [p.section for p in corpus.passages_of(doc_id)] == ["symptoms", "causes", "resolution", "notes"]


def test_passage_ids_are_unique_and_resolve_to_verbatim_text():
    corpus = load_corpus()
    assert len({p.passage_id for p in corpus.passages}) == len(corpus.passages)
    for p in corpus.passages:
        assert corpus.passage(p.passage_id) is p
        assert p.text and p.text in corpus.article(p.doc_id).content
        assert p.title in p.embedding_text
    assert corpus.passage("DOC-NOPE-001#resolution") is None


def test_numbered_resolution_steps_stay_in_one_passage():
    corpus = load_corpus()
    for doc_id, art in corpus.articles.items():
        steps = re.findall(r"^\d+\.", art.content, flags=re.MULTILINE)
        resolution = corpus.passage(f"{doc_id}#resolution").text
        assert steps and re.findall(r"^\d+\.", resolution, flags=re.MULTILINE) == steps


def test_plan_restricted_articles_are_marked():
    corpus = load_corpus()
    assert {d for d, a in corpus.articles.items() if a.restricted} == RESTRICTED
    locked = corpus.article("DOC-AUTH-003")
    assert not locked.allowed_for("standard") and not locked.allowed_for("unknown")
    assert locked.allowed_for("business") and locked.allowed_for("enterprise")
    assert corpus.article("DOC-AUTH-001").allowed_for("standard")


def test_article_without_sections_becomes_one_passage():
    passages = split_into_passages(article("# Test title\n\nJust one paragraph of advice."))
    assert [(p.passage_id, p.text) for p in passages] == [("DOC-T-001#full", "Just one paragraph of advice.")]


def test_repeated_headings_get_distinct_ids():
    passages = split_into_passages(article("# T\n## Notes\nfirst\n## Notes\nsecond"))
    assert [p.passage_id for p in passages] == ["DOC-T-001#notes", "DOC-T-001#notes_2"]


def test_fingerprint_follows_the_text():
    one = Corpus([article("# T\n## Symptoms\nslow")])
    same = Corpus([article("# T\n## Symptoms\nslow")])
    changed = Corpus([article("# T\n## Symptoms\nvery slow")])
    assert one.fingerprint() == same.fingerprint() != changed.fingerprint()
