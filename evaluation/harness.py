"""The evaluation harness (FR-11, FR-12; acceptance criteria A9 and A10): one command runs every ticket in a file
through the whole system, unattended, and writes the results and a metrics report.

    python -m evaluation.harness --input data/validation_tickets.json --output evaluation/results/validation

Writes to the output folder:
    responses.jsonl          one line per ticket: the reply sent, or the escalation with its hand-off summary
    escalation_queue.json    escalated and blocked tickets in the order a person should work them (FR-16)
    decisions.db             the decision log (SQLite); decisions.jsonl is the same log as JSON Lines
    metrics.json             every figure, exactly; metrics_report.md is the same, to read

Nothing stops the run part-way: a ticket that cannot be answered, a model outage or a bug on one ticket each end in
a logged escalation, and the run moves on. Exit code 0 means the run finished; 2 means the input could not be read.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from src import config
from src.classify import default_classifier
from src.corpus import load_corpus
from src.decision_log import DecisionLog
from src.generate import Generator
from src.index import SearchIndex, SearchIndexError
from src.ingest import IngestError, load_tickets
from src.llm import ModelClient
from src.pipeline import Pipeline
from src.retrieve import Retriever
from src.routing import kill_switch_on, queue_order

from evaluation import metrics as metrics_module

OUTPUT_FILES = ("responses.jsonl", "escalation_queue.json", "decisions.db", "decisions.jsonl", "metrics.json",
                "metrics_report.md")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def run(input_path: str | Path, output_dir: str | Path, *, embedder=None, model_client=None, use_cache: bool = True,
        provider: str | None = None, limit: int | None = None, kill_switch=kill_switch_on, echo=print) -> dict:
    """Process every ticket in input_path and write the results to output_dir. Returns the metrics."""
    started_at, started = _stamp(), time.perf_counter()
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    for name in OUTPUT_FILES:  # results from an earlier run into this folder are replaced, not mixed
        (output / name).unlink(missing_ok=True)

    tickets = load_tickets(input_path)
    if limit:
        tickets = tickets[:limit]
    echo(f"{len(tickets)} tickets from {input_path}")

    corpus = load_corpus()
    index = SearchIndex(corpus, embedder)
    try:
        index.ensure_built()
    except SearchIndexError as error:
        echo(f"WARNING: the search index is unavailable ({error}); tickets will be escalated")
    client = model_client
    if client is None:
        try:
            client = ModelClient(provider, use_cache=use_cache)
        except config.ConfigError as error:
            echo(f"WARNING: no language model ({error}); tickets that could be answered will be escalated")
    classifier = default_classifier()
    generator = Generator(client, corpus)
    log = DecisionLog(output / "decisions.db")
    pipeline = Pipeline(classifier, Retriever(corpus, index), generator, log, corpus,
                        customer_names={t.customer_name for t in tickets if t.customer_name},
                        kill_switch=kill_switch)

    outcomes = []
    width = len(str(len(tickets)))
    with open(output / "responses.jsonl", "w", encoding="utf-8") as responses:
        for number, ticket in enumerate(tickets, start=1):
            waited_before = float((getattr(client, "stats", None) or {}).get("waited_seconds", 0) or 0)
            outcome = pipeline.process(ticket)
            waited = float((getattr(client, "stats", None) or {}).get("waited_seconds", 0) or 0) - waited_before
            outcome["rate_limit_wait_seconds"] = round(waited, 1)
            outcomes.append(outcome)
            responses.write(json.dumps(outcome, ensure_ascii=False, default=str) + "\n")
            responses.flush()
            detail = ", ".join(outcome.get("citations") or []) if outcome["status"] == "answered" else outcome["rule"]
            echo(f"[{number:>{width}}/{len(tickets)}] {ticket.ticket_id}: {outcome['status']} ({detail}) "
                 f"{outcome['response_seconds']:.1f} s")

    queue = queue_order([{**o["escalation"], "ticket_id": o["ticket_id"], "status": o["status"]}
                         for o in outcomes if o["status"] != "answered"])
    (output / "escalation_queue.json").write_text(json.dumps(queue, indent=1, ensure_ascii=False), encoding="utf-8")
    log.export_jsonl(output / "decisions.jsonl")

    dev_file = config.DATA_DIR / "development_tickets.json"
    development_bodies = {t.body for t in load_tickets(dev_file)} if dev_file.exists() else set()
    run_info = {
        "run_id": log.run_id, "input": str(input_path), "output": str(output), "started": started_at,
        "finished": _stamp(), "duration_seconds": round(time.perf_counter() - started, 1),
        "model": getattr(client, "model", "none"), "prompt_version": generator.prompt_version,
        "classifier": classifier.version, "index": index.fingerprint,
        "retrieval_min_similarity": config.RETRIEVAL_MIN_SIMILARITY,
        "routing_min_confidence": config.ROUTING_MIN_CONFIDENCE, "kill_switch_on": kill_switch(),
    }
    figures = metrics_module.compute(tickets, outcomes, log, dict(getattr(client, "stats", {}) or {}), run_info,
                                     development_bodies)
    (output / "metrics.json").write_text(json.dumps(figures, indent=1, default=str), encoding="utf-8")
    (output / "metrics_report.md").write_text(metrics_module.report_markdown(figures), encoding="utf-8")
    log.close()

    v, b, rec = figures["volume"], figures["business"], figures["governance"]["reconciliation"]
    echo(f"\nDone in {run_info['duration_seconds']} s: {v['tickets_processed']} processed, "
         f"{v['answered_automatically']} answered automatically, {v['escalated']} escalated, "
         f"{v['blocked_by_guardrails']} blocked by guardrails.")
    echo(f"First contact resolution {b['first_contact_resolution_pct']}%, escalation rate {b['escalation_rate_pct']}%. "
         f"Decision log {'reconciles exactly' if rec['reconciled'] else 'DOES NOT reconcile'} with tickets processed.")
    echo(f"Results in {output}: {', '.join(OUTPUT_FILES)}")
    return figures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run every ticket in a file through the system and report.")
    parser.add_argument("--input", required=True, help="ticket file (JSON list, or JSON Lines)")
    parser.add_argument("--output", required=True, help="folder for the results (created if missing)")
    parser.add_argument("--no-cache", action="store_true", help="always call the model, ignoring cached answers")
    parser.add_argument("--provider", help="model provider to use instead of LLM_PROVIDER (groq or openrouter)")
    parser.add_argument("--limit", type=int, help="process only the first N tickets (for a quick check)")
    args = parser.parse_args(argv)
    try:
        run(args.input, args.output, use_cache=not args.no_cache, provider=args.provider, limit=args.limit)
    except IngestError as error:
        print(f"Cannot read the tickets: {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
