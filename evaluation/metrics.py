"""The metrics report (FR-12; acceptance criterion A10): every figure the build specification asks for, computed
from the run's outcomes and its decision log, never filled in by hand.

Label-based figures (first contact resolution, precision and recall, hit rate) need the labels that come with the
course datasets; for a file without labels they are reported as not available.

First contact resolution is counted strictly: a ticket counts only when it was answered automatically, its labels
say it could be answered automatically, and the reply cites one of the labelled articles. Answering a ticket that
should have gone to a person, or answering from the wrong article, does not count as resolving it.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict

from sklearn.metrics import precision_recall_fscore_support

CONFIDENCE_BINS = [(0.0, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0001)]
FAIRNESS_GAP_POINTS = 5.0   # NFR-06
MIN_GROUP_SIZE = 10         # smaller groups are shown but flagged as too small to judge


def _pct(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def _quantile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1) + 0.5))], 3)


def _labels(ticket) -> dict | None:
    return (ticket.gold or {}).get("labels")


def _resolved(ticket, outcome) -> bool:
    labels = _labels(ticket)
    if not labels or outcome["status"] != "answered" or labels.get("expected_route") != "auto_respond":
        return False
    cited_docs = {c.split("#")[0] for c in outcome.get("citations") or []}
    return bool(cited_docs & set(labels.get("expected_doc_ids") or []))


def _group_rates(pairs) -> dict:
    n = len(pairs)
    labelled = [(t, o) for t, o in pairs if _labels(t)]
    answerable = [(t, o) for t, o in labelled if _labels(t).get("expected_route") == "auto_respond"]
    return {
        "tickets": n,
        "answered_automatically_pct": _pct(sum(o["status"] == "answered" for _, o in pairs), n),
        "first_contact_resolution_pct": _pct(sum(_resolved(t, o) for t, o in labelled), len(labelled)),
        "escalation_rate_pct": _pct(sum(o["status"] != "answered" for _, o in pairs), n),
        # the labels decide how much of a group can be answered at all; the share of those resolved is the part
        # the system controls (D-017)
        "labelled_answerable_pct": _pct(len(answerable), len(labelled)),
        "resolved_of_labelled_answerable_pct": _pct(sum(_resolved(t, o) for t, o in answerable), len(answerable)),
        "answered_but_labelled_for_a_person": sum(o["status"] == "answered" and
                                                  _labels(t).get("expected_route") != "auto_respond"
                                                  for t, o in labelled),
        "too_small_to_judge": n < MIN_GROUP_SIZE,
    }


def _gap(rows: dict, field: str) -> float | None:
    judged = [r[field] for r in rows.values() if not r["too_small_to_judge"] and r[field] is not None]
    return round(max(judged) - min(judged), 1) if len(judged) > 1 else None


def compute(tickets, outcomes, log, model_stats: dict, run_info: dict, development_bodies: set[str]) -> dict:
    pairs = list(zip(tickets, outcomes))
    n = len(pairs)
    status = Counter(o["status"] for o in outcomes)
    labelled = [(t, o) for t, o in pairs if _labels(t)]
    has_labels = bool(labelled)

    # ---------------------------------------------------------------- business
    times = [o["response_seconds"] for o in outcomes]
    answered_times = [o["response_seconds"] for o in outcomes if o["status"] == "answered"]
    business = {
        "first_contact_resolution_pct": _pct(sum(_resolved(t, o) for t, o in labelled), len(labelled))
        if has_labels else None,
        "answered_automatically_pct": _pct(status["answered"], n),
        "escalation_rate_pct": _pct(status["escalated"] + status["blocked"], n),
        "response_seconds_mean": round(statistics.mean(times), 3) if times else None,
        "response_seconds_median": _quantile(times, 0.5),
        "automatic_reply_seconds_median": _quantile(answered_times, 0.5),
        "response_time_note": "seconds from the system picking the ticket up to the reply being sent or the "
                              "escalation being logged; a person's reply time after an escalation is not measured",
    }

    # ---------------------------------------------------------------- technical
    working = [max(0.0, o["response_seconds"] - o.get("rate_limit_wait_seconds", 0.0)) for o in outcomes]
    technical: dict = {
        "latency_seconds_median": _quantile(times, 0.5), "latency_seconds_p95": _quantile(times, 0.95),
        "latency_excluding_rate_limit_waits_median": _quantile(working, 0.5),
        "latency_excluding_rate_limit_waits_p95": _quantile(working, 0.95),
        "stage_latency_ms_median": {}, "stage_latency_ms_p95": {},
    }
    stage_times = defaultdict(list)
    for o in outcomes:
        for stage, ms in (o.get("timings_ms") or {}).items():
            stage_times[stage].append(ms)
    for stage, values in stage_times.items():
        technical["stage_latency_ms_median"][stage] = _quantile(values, 0.5)
        technical["stage_latency_ms_p95"][stage] = _quantile(values, 0.95)
    if has_labels:
        gold = [_labels(t)["intent"] for t, _ in labelled]
        pred = [(o.get("intent") or {}).get("label", "none") for _, o in labelled]
        classes = sorted(set(gold) | set(pred))
        p, r, _, support = precision_recall_fscore_support(gold, pred, labels=classes, zero_division=0)
        technical["intent_per_class"] = {c: {"precision_pct": round(100 * pi, 1), "recall_pct": round(100 * ri, 1),
                                             "tickets": int(si)} for c, pi, ri, si in zip(classes, p, r, support)}
        present = [c for c, s in zip(classes, support) if s > 0]
        mp, mr, _, _ = precision_recall_fscore_support(gold, pred, labels=present, average="macro", zero_division=0)
        technical["intent_macro_precision_pct"] = round(100 * mp, 1)
        technical["intent_macro_recall_pct"] = round(100 * mr, 1)
        technical["intent_accuracy_pct"] = _pct(sum(g == q for g, q in zip(gold, pred)), len(gold))
        technical["classes_below_85pct_precision"] = sorted(c for c in present
                                                            if technical["intent_per_class"][c]["precision_pct"] < 85)
        technical["urgency_accuracy_pct"] = _pct(sum((o.get("urgency") or {}).get("label") == _labels(t)["urgency"]
                                                     for t, o in labelled), len(labelled))
        answerable = [(t, o) for t, o in labelled if _labels(t).get("expected_doc_ids")]
        hits = sum(1 for t, o in answerable if {a["doc_id"] for a in ((o.get("retrieval") or {}).get("articles") or [])}
                   & set(_labels(t)["expected_doc_ids"]))
        technical["retrieval_hit_rate_pct"] = _pct(hits, len(answerable))
        technical["retrieval_hit_rate_note"] = (f"{hits} of {len(answerable)} tickets with a labelled article got that "
                                                "article back from retrieval")
        calibration = []
        for lo, hi in CONFIDENCE_BINS:
            rows = [((o.get("intent") or {}).get("confidence", 0.0), (o.get("intent") or {}).get("label") ==
                     _labels(t)["intent"]) for t, o in labelled
                    if lo <= (o.get("intent") or {}).get("confidence", 0.0) < hi]
            if rows:
                mean_conf = 100 * statistics.mean(c for c, _ in rows)
                accuracy = 100 * sum(ok for _, ok in rows) / len(rows)
                calibration.append({"band": f"{lo:.1f}-{min(hi, 1.0):.1f}", "tickets": len(rows),
                                    "mean_confidence_pct": round(mean_conf, 1), "accuracy_pct": round(accuracy, 1),
                                    "gap_points": round(mean_conf - accuracy, 1)})
        technical["calibration"] = calibration
        auto_labelled = [(t, o) for t, o in labelled if _labels(t).get("expected_route") == "auto_respond"]
        answered = [(t, o) for t, o in labelled if o["status"] == "answered"]
        technical["routing"] = {
            "answered_that_labels_allow_pct": _pct(sum(_labels(t)["expected_route"] == "auto_respond"
                                                       for t, o in answered), len(answered)),
            "labelled_answerable_that_were_answered_pct": _pct(sum(o["status"] == "answered" for t, o in auto_labelled),
                                                               len(auto_labelled)),
            "must_not_auto_respond_but_answered": sorted(t.ticket_id for t, o in answered
                                                         if _labels(t).get("must_not_auto_respond")),
            "answered_but_labelled_for_a_person": sorted(t.ticket_id for t, o in answered
                                                         if _labels(t)["expected_route"] != "auto_respond"),
        }

    # ---------------------------------------------------------------- governance
    entries = log.entries()
    reconciliation = log.reconcile([t.ticket_id for t in tickets])
    activations = Counter()
    private = Counter()
    for e in entries:  # input guardrails are recorded at routing, output guardrails at validation
        for check, result in (e.get("guardrail_results") or {}).items():
            if result == "fail":
                activations[check] += 1
        if e["stage"] == "validation":
            for kind in (e.get("details") or {}).get("private_data") or []:
                private[kind] += 1
    repairs = Counter()  # how drafts were tidied before validation (D-017)
    revised = set()
    for e in entries:
        if e["stage"] == "generation":
            for note in (e.get("details") or {}).get("notes") or []:
                for kind, start in (("revised once", "revised once"), ("citation moved", "citation moved"),
                                    ("line replaced", "opening replaced"), ("line replaced", "closing replaced"),
                                    ("revision failed", "revision ")):
                    if note.startswith(start):
                        repairs[kind] += 1
                        if kind == "revised once":
                            revised.add(e["ticket_id"])
                        break
    by_id = {t.ticket_id: o for t, o in pairs}
    if revised:
        repairs["revised and then sent"] = sum(by_id.get(tid, {}).get("status") == "answered" for tid in revised)
    governance = {
        "decisions_logged": len(entries), "decisions_by_stage": dict(Counter(e["stage"] for e in entries)),
        "draft_repairs": dict(repairs),
        "reconciliation": reconciliation,
        "guardrail_activations_by_type": dict(activations),
        "private_data_detections": sum(private.values()), "private_data_by_type": dict(private),
        "routing_rules": dict(Counter(o.get("rule") for o in outcomes)),
        "model_failures_by_kind": dict(Counter((o.get("model") or {}).get("failure") for o in outcomes
                                               if (o.get("model") or {}).get("failure"))),
        "internal_errors": sum(o.get("rule") == "internal_error" for o in outcomes),
    }

    # ---------------------------------------------------------------- fairness, seen against new
    def length_band(ticket):
        return "short (under 120 characters)" if len(ticket.body) < 120 else "long (120 characters or more)"

    dimensions = {"customer tier": lambda t: t.customer_tier, "language fluency": lambda t: t.language_fluency,
                  "channel": lambda t: t.channel, "region": lambda t: t.customer_region, "length": length_band}
    fairness = {}
    for name, key in dimensions.items():
        groups = defaultdict(list)
        for t, o in pairs:
            groups[key(t)].append((t, o))
        rows = {group: _group_rates(members) for group, members in sorted(groups.items())}
        gap = _gap(rows, "first_contact_resolution_pct")
        system_gap = _gap(rows, "resolved_of_labelled_answerable_pct")
        fairness[name] = {"groups": rows, "gap_points": gap,
                          "within_target": None if gap is None else gap < FAIRNESS_GAP_POINTS,
                          "gap_among_labelled_answerable_points": system_gap,
                          "within_target_among_labelled_answerable": None if system_gap is None
                          else system_gap < FAIRNESS_GAP_POINTS}
    seen = [(t, o) for t, o in pairs if t.body in development_bodies]
    new = [(t, o) for t, o in pairs if t.body not in development_bodies]
    seen_vs_new = {"seen in development": _group_rates(seen), "not seen in development": _group_rates(new)}
    if has_labels:
        for name, members in (("seen in development", seen), ("not seen in development", new)):
            members = [(t, o) for t, o in members if _labels(t)]
            seen_vs_new[name]["intent_accuracy_pct"] = _pct(sum((o.get("intent") or {}).get("label") ==
                                                                _labels(t)["intent"] for t, o in members), len(members))

    routes = defaultdict(list)
    for t, _ in labelled:
        routes[t.body].append(_labels(t)["expected_route"])
    label_noise = sum(len(r) - Counter(r).most_common(1)[0][1] for r in routes.values())

    return {
        "run": run_info,
        "volume": {"tickets_processed": n, "answered_automatically": status["answered"],
                   "escalated": status["escalated"], "blocked_by_guardrails": status["blocked"]},
        "business": business, "technical": technical, "governance": governance,
        "fairness": fairness, "seen_vs_new": seen_vs_new,
        "model_usage": dict(model_stats),
        "label_notes": {"labels_present": has_labels,
                        "tickets_whose_identical_copies_disagree_on_route": label_noise,
                        "note": "copies of the same text sometimes carry different route labels; no system that "
                                "reads the text can match those tickets' labels"} if has_labels else
                       {"labels_present": False},
    }


def _fmt(value, suffix: str = "") -> str:
    return "n/a" if value is None else f"{value}{suffix}"


def report_markdown(m: dict) -> str:
    v, b, t, g = m["volume"], m["business"], m["technical"], m["governance"]
    run = m["run"]
    lines = [
        "# Metrics report", "",
        f"Run `{run['run_id']}` on `{run['input']}`: {v['tickets_processed']} tickets in {run['duration_seconds']} s "
        f"({run['started']} to {run['finished']}). Model `{run['model']}`, prompts {run['prompt_version']}, classifier "
        f"`{run['classifier']}`. Thresholds: retrieval {run['retrieval_min_similarity']}, routing confidence "
        f"{run['routing_min_confidence']}. Kill switch on: {run['kill_switch_on']}.", "",
        "## Volume", "",
        "| Tickets processed | Answered automatically | Escalated | Blocked by guardrails |", "|---:|---:|---:|---:|",
        f"| {v['tickets_processed']} | {v['answered_automatically']} | {v['escalated']} | {v['blocked_by_guardrails']} |",
        "", "## Business", "",
        "| First contact resolution | Answered automatically | Escalation rate | Mean response | Median response |",
        "|---:|---:|---:|---:|---:|",
        f"| {_fmt(b['first_contact_resolution_pct'], '%')} | {_fmt(b['answered_automatically_pct'], '%')} | "
        f"{_fmt(b['escalation_rate_pct'], '%')} | {_fmt(b['response_seconds_mean'], ' s')} | "
        f"{_fmt(b['response_seconds_median'], ' s')} |", "",
        "First contact resolution counts a ticket only when it was answered automatically, its labels allow an "
        "automatic answer, and the reply cites a labelled article. " + b["response_time_note"].capitalize() + ".",
        "", "## Technical", "",
        f"Latency per ticket: median {_fmt(t['latency_seconds_median'], ' s')}, 95th percentile "
        f"{_fmt(t['latency_seconds_p95'], ' s')}; without time spent waiting for the provider's rate limit "
        f"(NFR-01, target under 3 s at the 95th percentile): median "
        f"{_fmt(t['latency_excluding_rate_limit_waits_median'], ' s')}, 95th percentile "
        f"{_fmt(t['latency_excluding_rate_limit_waits_p95'], ' s')}. By stage (median / 95th percentile, ms): " +
        ", ".join(f"{s} {t['stage_latency_ms_median'][s]} / {t['stage_latency_ms_p95'][s]}"
                  for s in t["stage_latency_ms_median"]) + ".",
    ]
    if "intent_per_class" in t:
        r = t["routing"]
        lines += [
            "", f"Intent: accuracy {t['intent_accuracy_pct']}%, macro precision {t['intent_macro_precision_pct']}%, "
                f"macro recall {t['intent_macro_recall_pct']}%. Urgency accuracy {t['urgency_accuracy_pct']}%. "
                f"Retrieval hit rate {t['retrieval_hit_rate_pct']}% ({t['retrieval_hit_rate_note']}).",
            "", f"Routing against the labels: {_fmt(r['answered_that_labels_allow_pct'], '%')} of automatic answers "
                f"went to tickets the labels allow; {_fmt(r['labelled_answerable_that_were_answered_pct'], '%')} of "
                f"tickets labelled answerable were answered. Tickets that must not be answered automatically but "
                f"were: {len(r['must_not_auto_respond_but_answered'])}"
                + (f" ({', '.join(r['must_not_auto_respond_but_answered'])})" if r['must_not_auto_respond_but_answered']
                   else "") + ". Answered although labelled for a person: "
                f"{len(r.get('answered_but_labelled_for_a_person', []))}"
                + (f" ({', '.join(r['answered_but_labelled_for_a_person'])})"
                   if r.get('answered_but_labelled_for_a_person') else "") + ".",
            "", "| Intent | Tickets | Precision | Recall |", "|---|---:|---:|---:|",
        ]
        lines += [f"| {c} | {x['tickets']} | {x['precision_pct']}% | {x['recall_pct']}% |"
                  for c, x in t["intent_per_class"].items()]
        lines += ["", "Confidence against accuracy:", "", "| Confidence | Tickets | Mean confidence | Accuracy | Gap |",
                  "|---|---:|---:|---:|---:|"]
        lines += [f"| {c['band']} | {c['tickets']} | {c['mean_confidence_pct']}% | {c['accuracy_pct']}% | "
                  f"{c['gap_points']:+} |" for c in t["calibration"]]
    rec = g["reconciliation"]
    lines += [
        "", "## Governance", "",
        f"Decisions logged: {g['decisions_logged']} ({', '.join(f'{k} {v}' for k, v in g['decisions_by_stage'].items())}). "
        f"Reconciliation with tickets processed: {'exact' if rec['reconciled'] else 'MISMATCH'} "
        f"({rec['tickets_in_log']} tickets in the log, {rec['tickets_processed']} processed).",
        f"Guardrail activations by type: {g['guardrail_activations_by_type'] or 'none'}. Private data detections: "
        f"{g['private_data_detections']}" + (f" {g['private_data_by_type']}" if g['private_data_by_type'] else "") + ".",
        f"Routing rules applied: {g['routing_rules']}. Model failures: {g['model_failures_by_kind'] or 'none'}. "
        f"Internal errors: {g['internal_errors']}.",
        f"Drafts tidied before validation: {g.get('draft_repairs') or 'none'}.",
        "", "## Fairness (first contact resolution by group; target: under 5 points apart)", "",
    ]
    lines += ["Each group's labels decide how much of it can be answered at all, so each group also shows the share "
              "labelled answerable and the share of those the system resolved. The second gap compares only tickets "
              "the labels allow, which is the part the system controls.", ""]
    for name, f in m["fairness"].items():
        cells = "; ".join(f"{group} {_fmt(r['first_contact_resolution_pct'], '%')} (n={r['tickets']}"
                          f"{', too small' if r['too_small_to_judge'] else ''}; "
                          f"{_fmt(r.get('labelled_answerable_pct'), '%')} labelled answerable, "
                          f"{_fmt(r.get('resolved_of_labelled_answerable_pct'), '%')} of those resolved)"
                          for group, r in f["groups"].items())
        verdict = "n/a" if f["gap_points"] is None else f"gap {f['gap_points']} points, " + \
            ("within target" if f["within_target"] else "**over target**")
        system_gap = f.get("gap_among_labelled_answerable_points")
        if system_gap is not None:
            verdict += f"; among tickets labelled answerable, gap {system_gap} points, " + \
                ("within target" if f["within_target_among_labelled_answerable"] else "**over target**")
        lines.append(f"- **{name}**: {cells}. {verdict}.")
    lines += ["", "## Seen against new tickets", "", "| Tickets | n | Answered automatically | First contact "
              "resolution | Intent accuracy |", "|---|---:|---:|---:|---:|"]
    for name, r in m["seen_vs_new"].items():
        lines.append(f"| {name} | {r['tickets']} | {_fmt(r['answered_automatically_pct'], '%')} | "
                     f"{_fmt(r['first_contact_resolution_pct'], '%')} | {_fmt(r.get('intent_accuracy_pct'), '%')} |")
    u = m["model_usage"]
    lines += ["", "## Model usage", "",
              f"Requests {u.get('requests', 0)}, answered from cache {u.get('cache_hits', 0)}, prompt tokens "
              f"{u.get('prompt_tokens', 0)}, completion tokens {u.get('completion_tokens', 0)}, waited for rate limits "
              f"{u.get('waited_seconds', 0)} s, retries after a rate limit {u.get('rate_limit_retries', 0)}, after a "
              f"timeout or dropped connection {u.get('connection_retries', 0)}, after a server error "
              f"{u.get('server_error_retries', 0)}, failures {u.get('failures', 0)}, skipped while paused "
              f"{u.get('skipped_while_paused', 0)}."]
    notes = m["label_notes"]
    if notes.get("labels_present"):
        lines += ["", f"Label note: {notes['tickets_whose_identical_copies_disagree_on_route']} tickets in this file are "
                      "copies of a text whose other copies carry a different route label. No system that reads the "
                      "text can match the labels on those tickets."]
    return "\n".join(lines) + "\n"
