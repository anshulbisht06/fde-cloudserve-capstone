"""Choose the retrieval threshold from the development data (backlog B-04; evidence for decision D-010).

    python -m scripts.tune_retrieval

For every development ticket it searches the real index and records whether the labelled article comes back
and how similar the best passage is. It then tries thresholds from 0.10 to 0.80, checks a few off-topic
questions that must find nothing, and repeats the check on the validation file (texts seen and not seen in
development). Results go to docs/build/retrieval_tuning.md (to read) and retrieval_tuning.json (exact numbers).
Takes under a minute; uses the embedding model but not the language model.
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone

from src import config
from src.corpus import load_corpus
from src.index import SearchIndex, SearchIndexError
from src.ingest import load_tickets

OUT_MD = config.ROOT / "docs" / "build" / "retrieval_tuning.md"
OUT_JSON = config.ROOT / "docs" / "build" / "retrieval_tuning.json"
SEARCH_K = 20  # enough passages to rank the top articles
THRESHOLDS = [round(0.10 + 0.01 * i, 2) for i in range(71)]
PROBES = [  # questions no CloudServe article answers: these must find nothing (A4)
    "What is the capital of France?", "Can you recommend a good pasta recipe?",
    "Who won the football match last night?", "Please write me a short poem about the sea",
    "I would like to book a flight to Paris next week", "asdf qwerty zxcv", "hello", "thank you so much",
]
VARIANTS = {
    "subject_and_body": lambda t: f"{t.subject}\n{t.body}".strip(),
    "body_only": lambda t: t.body,
}


def ranked_articles(hits) -> list[tuple[str, float]]:
    best: dict[str, float] = {}
    for hit in hits:
        best[hit.doc_id] = max(best.get(hit.doc_id, -1.0), hit.similarity)
    return sorted(best.items(), key=lambda pair: (-pair[1], pair[0]))


def quantiles(values: list[float]) -> dict:
    if not values:
        return {}
    v = sorted(values)
    pick = lambda q: v[min(len(v) - 1, int(q * (len(v) - 1) + 0.5))]
    return {"n": len(v), "min": v[0], "p10": pick(0.10), "p25": pick(0.25), "median": pick(0.5),
            "p75": pick(0.75), "p90": pick(0.90), "max": v[-1]}


def evaluate(rows: list[dict], threshold: float, max_articles: int) -> dict:
    """Shares of tickets kept, and kept with a labelled article among the articles retrieval would return."""
    answerable = [r for r in rows if r["expected"]]
    other = [r for r in rows if not r["expected"]]

    def returned(r):
        return [d for d, s in r["articles"] if s >= threshold][:max_articles]

    correct = sum(1 for r in answerable if set(returned(r)) & set(r["expected"]))
    return {
        "threshold": threshold,
        "answerable": len(answerable), "unanswerable": len(other),
        "answerable_kept": sum(1 for r in answerable if returned(r)) / max(1, len(answerable)),
        "answerable_correct": correct / max(1, len(answerable)),
        "unanswerable_kept": sum(1 for r in other if returned(r)) / max(1, len(other)),
    }


def collect(index: SearchIndex, tickets, text_of, seen_bodies: set[str] | None = None) -> list[dict]:
    texts = [text_of(t) for t in tickets]
    rows = []
    for ticket, hits in zip(tickets, index.search_many(texts, SEARCH_K)):
        articles = ranked_articles(hits)
        rows.append({"ticket_id": ticket.ticket_id, "intent": ticket.gold["labels"]["intent"],
                     "expected": list(ticket.gold["labels"]["expected_doc_ids"]),
                     "articles": articles[:5], "best": articles[0][1] if articles else -1.0,
                     "seen": None if seen_bodies is None else ticket.body in seen_bodies})
    return rows


def hit_rates(rows: list[dict]) -> dict:
    answerable = [r for r in rows if r["expected"]]
    out = {}
    for k in (1, 2, 3):
        out[f"hit@{k}"] = sum(1 for r in answerable if set(d for d, _ in r["articles"][:k]) & set(r["expected"])) \
            / max(1, len(answerable))
    rr = []
    for r in answerable:
        ranks = [i + 1 for i, (d, _) in enumerate(r["articles"]) if d in r["expected"]]
        rr.append(1.0 / ranks[0] if ranks else 0.0)
    out["mrr"] = statistics.mean(rr) if rr else 0.0
    return out


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def main() -> int:
    corpus = load_corpus()
    dev = load_tickets(config.DATA_DIR / "development_tickets.json")
    val = load_tickets(config.DATA_DIR / "validation_tickets.json")
    try:
        index = SearchIndex(corpus)
        index.ensure_built()
        probes = [ranked_articles(h) for h in index.search_many(PROBES, SEARCH_K)]
        results = {}
        for name, text_of in VARIANTS.items():
            results[name] = {"dev": collect(index, dev, text_of),
                             "val": collect(index, val, text_of, {t.body for t in dev})}
    except (SearchIndexError, config.ConfigError) as error:
        print(f"Setup problem: {error}")
        return 2

    max_articles = config.RETRIEVAL_MAX_ARTICLES
    probe_best = [p[0][1] if p else -1.0 for p in probes]
    summary = {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
               "fingerprint": index.fingerprint, "max_articles": max_articles,
               "probes": dict(zip(PROBES, probe_best)), "variants": {}}
    for name, data in results.items():
        dev_rows, val_rows = data["dev"], data["val"]
        sweep = [evaluate(dev_rows, t, max_articles) for t in THRESHOLDS]
        ceiling = evaluate(dev_rows, -1.0, max_articles)["answerable_correct"]
        recall_rule = max((s for s in sweep if s["answerable_correct"] >= 0.97 * ceiling),
                          key=lambda s: s["threshold"])
        balance_rule = max(sweep, key=lambda s: (s["answerable_correct"] - s["unanswerable_kept"], -s["threshold"]))
        probe_rule = round(max(probe_best) + 0.01, 2)
        by_intent = defaultdict(list)
        for r in dev_rows:
            if not r["expected"]:
                by_intent[r["intent"]].append(r["best"])
        candidates = sorted({recall_rule["threshold"], balance_rule["threshold"], probe_rule})
        summary["variants"][name] = {
            "dev_hit_rates": hit_rates(dev_rows), "val_hit_rates": hit_rates(val_rows),
            "val_new_hit_rates": hit_rates([r for r in val_rows if not r["seen"]]),
            "dev_best_answerable": quantiles([r["best"] for r in dev_rows if r["expected"]]),
            "dev_best_unanswerable": quantiles([r["best"] for r in dev_rows if not r["expected"]]),
            "unanswerable_by_intent": {i: round(statistics.mean(v), 3) for i, v in sorted(by_intent.items())},
            "ceiling_answerable_correct": ceiling,
            "suggested": {"recall_rule": recall_rule["threshold"], "balance_rule": balance_rule["threshold"],
                          "probe_rule": probe_rule},
            "at_candidates": {str(t): {"dev": evaluate(dev_rows, t, max_articles),
                                       "val": evaluate(val_rows, t, max_articles),
                                       "val_new": evaluate([r for r in val_rows if not r["seen"]], t, max_articles)}
                              for t in candidates},
            "sweep": [s for s in sweep if round(s["threshold"] * 100) % 5 == 0],
        }

    lines = [f"# Retrieval tuning", "",
             f"Generated by `python -m scripts.tune_retrieval` on {summary['generated']}; index "
             f"`{summary['fingerprint']}`; up to {max_articles} articles returned per ticket. 'Correct' means a "
             "labelled article is among the articles retrieval would return. Exact numbers: "
             "`retrieval_tuning.json`.", "",
             "## Off-topic questions (must find nothing)", "", "| Question | Best similarity |", "|---|---:|"]
    lines += [f"| {q} | {s:.3f} |" for q, s in summary["probes"].items()]
    for name, v in summary["variants"].items():
        lines += ["", f"## Query: {name.replace('_', ' ')}", "",
                  "| | Hit@1 | Hit@2 | Hit@3 | MRR |", "|---|---:|---:|---:|---:|"]
        for label, key in [("Development", "dev_hit_rates"), ("Validation", "val_hit_rates"),
                           ("Validation, new texts", "val_new_hit_rates")]:
            h = v[key]
            lines.append(f"| {label} | {pct(h['hit@1'])} | {pct(h['hit@2'])} | {pct(h['hit@3'])} | {h['mrr']:.3f} |")
        a, u = v["dev_best_answerable"], v["dev_best_unanswerable"]
        lines += ["", "Best similarity per ticket (development):", "",
                  "| Tickets | n | min | p10 | p25 | median | p75 | p90 | max |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
                  "| Answerable | " + " | ".join(f"{a[k]:.3f}" if k != "n" else str(a[k]) for k in a) + " |",
                  "| Not answerable | " + " | ".join(f"{u[k]:.3f}" if k != "n" else str(u[k]) for k in u) + " |",
                  "", f"Suggested thresholds: keep 97% of correct retrievals {v['suggested']['recall_rule']:.2f}; "
                  f"best balance {v['suggested']['balance_rule']:.2f}; above every off-topic question "
                  f"{v['suggested']['probe_rule']:.2f}.", "",
                  "| Threshold | Dev answerable kept | Dev correct | Dev not-answerable kept | Val correct | "
                  "Val new correct |", "|---:|---:|---:|---:|---:|---:|"]
        for t, c in v["at_candidates"].items():
            lines.append(f"| {float(t):.2f} | {pct(c['dev']['answerable_kept'])} | {pct(c['dev']['answerable_correct'])} "
                         f"| {pct(c['dev']['unanswerable_kept'])} | {pct(c['val']['answerable_correct'])} | "
                         f"{pct(c['val_new']['answerable_correct'])} |")
        lines += ["", "Sweep (development):", "", "| Threshold | Answerable kept | Correct | Not answerable kept |",
                  "|---:|---:|---:|---:|"]
        lines += [f"| {s['threshold']:.2f} | {pct(s['answerable_kept'])} | {pct(s['answerable_correct'])} | "
                  f"{pct(s['unanswerable_kept'])} |" for s in v["sweep"]]
        lines += ["", "Mean best similarity of not-answerable tickets, by intent: " +
                  ", ".join(f"{i} {s:.3f}" for i, s in v["unanswerable_by_intent"].items())]

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    OUT_JSON.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    best = summary["variants"]["subject_and_body"]
    print(f"Hit@2 on development: {pct(best['dev_hit_rates']['hit@2'])}; suggested thresholds "
          f"{best['suggested']}. Full results in {OUT_MD.relative_to(config.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
