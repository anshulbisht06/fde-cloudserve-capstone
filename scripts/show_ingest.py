"""Ingest checkpoint (backlog B-02): print one normalised ticket from each channel.

    python -m scripts.show_ingest
    python -m scripts.show_ingest --file data/validation_tickets.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

from src import config
from src.ingest import CHANNELS, IngestError, load_tickets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show how tickets from each channel are normalised.")
    parser.add_argument("--file", default=str(config.DATA_DIR / "development_tickets.json"),
                        help="ticket file to load (default: the development set)")
    args = parser.parse_args(argv)
    try:
        tickets = load_tickets(args.file)
    except IngestError as error:
        print(f"Cannot load tickets: {error}")
        return 2

    by_channel = Counter(t.channel for t in tickets)
    problems = Counter(p for t in tickets for p in t.problems)
    print(f"{len(tickets)} tickets from {args.file}: "
          + ", ".join(f"{channel} {count}" for channel, count in sorted(by_channel.items())))
    print("Repaired or flagged: " + (", ".join(f"{p} ({n})" for p, n in problems.most_common()) or "nothing"))
    for channel in CHANNELS:
        ticket = next((t for t in tickets if t.channel == channel), None)
        print(f"\n--- {channel} ---")
        print(json.dumps(ticket.to_dict(), indent=2, ensure_ascii=False) if ticket else "no ticket from this channel")
    return 0


if __name__ == "__main__":
    sys.exit(main())
