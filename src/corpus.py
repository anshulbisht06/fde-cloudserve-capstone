"""The knowledge base: Ines's 29 support articles, split into passages that retrieval can return and replies
can cite (FR-03, FR-07; acceptance criteria A4 and A6).

Every article has the same layout: a title, an 'Applies to' line, then Symptoms, Common causes, Resolution
and Notes sections. Each section becomes one passage, so a numbered resolution is never cut part-way (the
Dataset Guide warns against that). Each passage gets an ID such as 'DOC-AUTH-001#resolution', which is what
citations point to, and which resolves back to the exact text through Corpus.passage().

Only these articles are ever used as a source of answers. Past replies and agents' private answer files are
deliberately excluded (FR-17).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from src import config

DOCUMENTATION_FILE = config.DATA_DIR / "documentation.json"
RESTRICTED_MARKER = "business and enterprise"  # 'Applies to' text of articles not for standard-plan customers
SECTION_IDS = {"symptoms": "symptoms", "common causes": "causes", "resolution": "resolution", "notes": "notes"}


@dataclass(frozen=True)
class Article:
    doc_id: str
    title: str
    category: str
    applies_to: str
    content: str
    related_docs: tuple[str, ...]
    last_reviewed_days_ago: int | None

    @property
    def restricted(self) -> bool:
        """True for articles that apply only to the Business and Enterprise plans (FR-04)."""
        return RESTRICTED_MARKER in self.applies_to.lower()

    def allowed_for(self, tier: str) -> bool:
        """Standard-plan and unknown-tier customers never get a restricted article."""
        return not self.restricted or tier in ("business", "enterprise")


@dataclass(frozen=True)
class Passage:
    passage_id: str      # e.g. DOC-AUTH-001#resolution
    doc_id: str
    section: str         # symptoms, causes, resolution, notes (or 'full' for an article without sections)
    heading: str         # the heading as written in the article
    text: str            # the section text, exactly as in the article
    title: str
    restricted: bool

    @property
    def embedding_text(self) -> str:
        """What gets embedded: the title gives each section its context."""
        return f"{self.title}\n{self.heading}\n{self.text}"


def _slug(heading: str) -> str:
    key = heading.strip().lower()
    return SECTION_IDS.get(key) or re.sub(r"[^a-z0-9]+", "_", key).strip("_") or "section"


def split_into_passages(article: Article) -> list[Passage]:
    """One passage per '## ' section; an article without sections becomes a single 'full' passage."""
    parts = re.split(r"^##\s+(.+?)\s*$", article.content, flags=re.MULTILINE)
    # parts = [text before the first section, heading 1, body 1, heading 2, body 2, ...]
    sections = [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]
    sections = [(heading, body) for heading, body in sections if body]
    if not sections:
        body = re.sub(r"^#\s+.*$", "", article.content, count=1, flags=re.MULTILINE).strip()
        sections = [("Full article", body or article.title)]
    passages, used = [], set()
    for heading, body in sections:
        section = "full" if heading == "Full article" else _slug(heading)
        while section in used:  # two sections with the same heading
            section += "_2"
        used.add(section)
        passages.append(Passage(f"{article.doc_id}#{section}", article.doc_id, section, heading, body,
                                article.title, article.restricted))
    return passages


class Corpus:
    """All articles and their passages, with lookups by ID."""

    def __init__(self, articles: list[Article]):
        self.articles = {a.doc_id: a for a in articles}
        if len(self.articles) != len(articles):
            raise ValueError("documentation contains duplicate doc_id values")
        self.passages = [p for a in articles for p in split_into_passages(a)]
        self._by_id = {p.passage_id: p for p in self.passages}

    def passage(self, passage_id: str) -> Passage | None:
        return self._by_id.get(passage_id)

    def article(self, doc_id: str) -> Article | None:
        return self.articles.get(doc_id)

    def passages_of(self, doc_id: str) -> list[Passage]:
        return [p for p in self.passages if p.doc_id == doc_id]

    def fingerprint(self) -> str:
        """Changes whenever any passage text changes, so a stale search index is rebuilt."""
        payload = json.dumps([[p.passage_id, p.embedding_text, p.restricted] for p in self.passages])
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def load_corpus(path: str | Path = DOCUMENTATION_FILE) -> Corpus:
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    articles = [
        Article(doc_id=str(r["doc_id"]), title=str(r.get("title") or r["doc_id"]),
                category=str(r.get("category") or ""), applies_to=str(r.get("applies_to") or ""),
                content=str(r.get("content") or ""), related_docs=tuple(r.get("related_docs") or ()),
                last_reviewed_days_ago=r.get("last_reviewed_days_ago"))
        for r in records
    ]
    return Corpus(articles)
