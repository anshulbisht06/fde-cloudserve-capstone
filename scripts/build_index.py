"""Build (or reuse) the search index and try a few questions (backlog B-03).

    python -m scripts.build_index
    python -m scripts.build_index --query "my invoice went up this month"

The first run downloads the embedding model (about 80 MB) to ~/.cache/chroma/onnx_models; later runs reuse
it, and reuse the index itself unless the articles or the model changed.
"""
from __future__ import annotations

import argparse
import sys
import time

from src import config
from src.corpus import load_corpus
from src.index import SearchIndex, SearchIndexError

# The first is Ines's example of a question keyword search cannot connect to the right article
SAMPLE_QUESTIONS = [
    "my deployment keeps dying",
    "there are charges on our invoice for a service we do not use",
    "how do I rotate an api key that may have leaked",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the search index and try some questions.")
    parser.add_argument("--query", action="append", help="a question to try (repeatable)")
    parser.add_argument("--k", type=int, default=3, help="passages to show per question (default 3)")
    args = parser.parse_args(argv)

    corpus = load_corpus()
    restricted = sum(a.restricted for a in corpus.articles.values())
    print(f"{len(corpus.articles)} articles, {len(corpus.passages)} passages; "
          f"{restricted} articles apply only to the Business and Enterprise plans")
    started = time.perf_counter()
    try:
        index = SearchIndex(corpus)
        stats = index.ensure_built()
        location = index.path.relative_to(config.ROOT) if index.path.is_relative_to(config.ROOT) else index.path
        print(f"{'Built' if stats['rebuilt'] else 'Reused'} the index at {location} "
              f"({stats['passages']} passages) in {time.perf_counter() - started:.1f} s")
        for question in args.query or SAMPLE_QUESTIONS:
            print(f'\n"{question}"')
            for hit in index.search(question, k=args.k):
                print(f"  {hit.similarity:.3f}  {hit.passage_id:<28} {corpus.article(hit.doc_id).title}")
    except (SearchIndexError, config.ConfigError) as error:
        print(f"Setup problem: {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
