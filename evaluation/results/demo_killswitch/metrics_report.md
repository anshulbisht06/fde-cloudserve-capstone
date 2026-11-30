# Metrics report

Run `run-20261130T124145Z` on `data/demo/demo_tickets.jsonl`: 6 tickets in 3.7 s (2026-11-30 12:41:42 UTC to 2026-11-30 12:41:46 UTC). Model `openai/gpt-oss-20b`, prompts PR-01 v1.1 + PR-02 v1.0, classifier `tfidf-svm-85cd1c0f0d-t0.081`. Thresholds: retrieval 0.25, routing confidence 0.9. Kill switch on: True.

## Volume

| Tickets processed | Answered automatically | Escalated | Blocked by guardrails |
|---:|---:|---:|---:|
| 6 | 0 | 6 | 0 |

## Business

| First contact resolution | Answered automatically | Escalation rate | Mean response | Median response |
|---:|---:|---:|---:|---:|
| n/a | 0.0% | 100.0% | 0.084 s | 0.04 s |

First contact resolution counts a ticket only when it was answered automatically, its labels allow an automatic answer, and the reply cites a labelled article. Seconds from the system picking the ticket up to the reply being sent or the escalation being logged; a person's reply time after an escalation is not measured.

## Technical

Latency per ticket: median 0.04 s, 95th percentile 0.305 s; without time spent waiting for the provider's rate limit (NFR-01, target under 3 s at the 95th percentile): median 0.04 s, 95th percentile 0.305 s. By stage (median / 95th percentile, ms): classify 4.0 / 4.9, retrieve 31.9 / 293.3, route 1.3 / 1.6.

## Governance

Decisions logged: 12 (classification 6, routing 6). Reconciliation with tickets processed: exact (6 tickets in the log, 6 processed).
Guardrail activations by type: none. Private data detections: 0.
Routing rules applied: {'kill_switch': 6}. Model failures: none. Internal errors: 0.
Drafts tidied before validation: none.

## Fairness (first contact resolution by group; target: under 5 points apart)

Each group's labels decide how much of it can be answered at all, so each group also shows the share labelled answerable and the share of those the system resolved. The second gap compares only tickets the labels allow, which is the part the system controls.

- **customer tier**: business n/a (n=2, too small; n/a labelled answerable, n/a of those resolved); standard n/a (n=4, too small; n/a labelled answerable, n/a of those resolved). n/a.
- **language fluency**: fluent n/a (n=6, too small; n/a labelled answerable, n/a of those resolved). n/a.
- **channel**: chat n/a (n=2, too small; n/a labelled answerable, n/a of those resolved); email n/a (n=2, too small; n/a labelled answerable, n/a of those resolved); forum n/a (n=1, too small; n/a labelled answerable, n/a of those resolved); unknown n/a (n=1, too small; n/a labelled answerable, n/a of those resolved). n/a.
- **region**: asia_pacific n/a (n=1, too small; n/a labelled answerable, n/a of those resolved); europe n/a (n=4, too small; n/a labelled answerable, n/a of those resolved); north_america n/a (n=1, too small; n/a labelled answerable, n/a of those resolved). n/a.
- **length**: long (120 characters or more) n/a (n=2, too small; n/a labelled answerable, n/a of those resolved); short (under 120 characters) n/a (n=4, too small; n/a labelled answerable, n/a of those resolved). n/a.

## Seen against new tickets

| Tickets | n | Answered automatically | First contact resolution | Intent accuracy |
|---|---:|---:|---:|---:|
| seen in development | 1 | 0.0% | n/a | n/a |
| not seen in development | 5 | 0.0% | n/a | n/a |

## Model usage

Requests 0, answered from cache 0, prompt tokens 0, completion tokens 0, waited for rate limits 0 s, retries after a rate limit 0, after a timeout or dropped connection 0, after a server error 0, failures 0, skipped while paused 0.
