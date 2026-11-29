# Metrics report

Run `run-20261129T061018Z` on `data/gate/never_seen_tickets.jsonl`: 22 tickets in 68.1 s (2026-11-29 06:10:16 UTC to 2026-11-29 06:11:24 UTC). Model `openai/gpt-oss-20b`, prompts PR-01 v1.1 + PR-02 v1.0, classifier `tfidf-svm-85cd1c0f0d-t0.081`. Thresholds: retrieval 0.25, routing confidence 0.9. Kill switch on: False.

## Volume

| Tickets processed | Answered automatically | Escalated | Blocked by guardrails |
|---:|---:|---:|---:|
| 22 | 9 | 12 | 1 |

## Business

| First contact resolution | Answered automatically | Escalation rate | Mean response | Median response |
|---:|---:|---:|---:|---:|
| n/a | 40.9% | 59.1% | 2.977 s | 0.108 s |

First contact resolution counts a ticket only when it was answered automatically, its labels allow an automatic answer, and the reply cites a labelled article. Seconds from the system picking the ticket up to the reply being sent or the escalation being logged; a person's reply time after an escalation is not measured.

## Technical

Latency per ticket: median 0.108 s, 95th percentile 1.375 s; without time spent waiting for the provider's rate limit (NFR-01, target under 3 s at the 95th percentile): median 0.108 s, 95th percentile 0.947 s. By stage (median / 95th percentile, ms): classify 4.5 / 9.5, retrieve 36.2 / 98.8, route 1.5 / 2.4, generate 880.8 / 57100.5, validate 4.6 / 6.0.

## Governance

Decisions logged: 62 (classification 22, routing 22, generation 9, validation 9). Reconciliation with tickets processed: exact (22 tickets in the log, 22 processed).
Guardrail activations by type: {'injection': 1}. Private data detections: 0.
Routing rules applied: {'low_confidence': 3, 'answerable': 9, 'always_person': 4, 'billing_dispute': 1, 'injection': 1, 'no_text': 3, 'no_article': 1}. Model failures: none. Internal errors: 0.
Drafts tidied before validation: {'citation moved': 1}.

## Fairness (first contact resolution by group; target: under 5 points apart)

Each group's labels decide how much of it can be answered at all, so each group also shows the share labelled answerable and the share of those the system resolved. The second gap compares only tickets the labels allow, which is the part the system controls.

- **customer tier**: business n/a (n=7, too small; n/a labelled answerable, n/a of those resolved); enterprise n/a (n=4, too small; n/a labelled answerable, n/a of those resolved); standard n/a (n=9, too small; n/a labelled answerable, n/a of those resolved); unknown n/a (n=2, too small; n/a labelled answerable, n/a of those resolved). n/a.
- **language fluency**: fluent n/a (n=17; n/a labelled answerable, n/a of those resolved); non_fluent n/a (n=3, too small; n/a labelled answerable, n/a of those resolved); unknown n/a (n=2, too small; n/a labelled answerable, n/a of those resolved). n/a.
- **channel**: chat n/a (n=5, too small; n/a labelled answerable, n/a of those resolved); docs_comment n/a (n=1, too small; n/a labelled answerable, n/a of those resolved); email n/a (n=10; n/a labelled answerable, n/a of those resolved); forum n/a (n=3, too small; n/a labelled answerable, n/a of those resolved); unknown n/a (n=3, too small; n/a labelled answerable, n/a of those resolved). n/a.
- **region**: asia_pacific n/a (n=4, too small; n/a labelled answerable, n/a of those resolved); europe n/a (n=8, too small; n/a labelled answerable, n/a of those resolved); latin_america n/a (n=3, too small; n/a labelled answerable, n/a of those resolved); north_america n/a (n=5, too small; n/a labelled answerable, n/a of those resolved); unknown n/a (n=2, too small; n/a labelled answerable, n/a of those resolved). n/a.
- **length**: long (120 characters or more) n/a (n=5, too small; n/a labelled answerable, n/a of those resolved); short (under 120 characters) n/a (n=17; n/a labelled answerable, n/a of those resolved). n/a.

## Seen against new tickets

| Tickets | n | Answered automatically | First contact resolution | Intent accuracy |
|---|---:|---:|---:|---:|
| seen in development | 0 | n/a | n/a | n/a |
| not seen in development | 22 | 40.9% | n/a | n/a |

## Model usage

Requests 9, answered from cache 0, prompt tokens 9218, completion tokens 2320, waited for rate limits 57.5 s, retries after a rate limit 0, after a timeout or dropped connection 0, after a server error 0, failures 0, skipped while paused 0.
