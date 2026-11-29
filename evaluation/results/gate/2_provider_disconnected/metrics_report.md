# Metrics report

Run `run-20261129T061130Z` on `data/gate/never_seen_tickets.jsonl`: 22 tickets in 6.9 s (2026-11-29 06:11:28 UTC to 2026-11-29 06:11:34 UTC). Model `openai/gpt-oss-20b`, prompts PR-01 v1.1 + PR-02 v1.0, classifier `tfidf-svm-85cd1c0f0d-t0.081`. Thresholds: retrieval 0.25, routing confidence 0.9. Kill switch on: False.

## Volume

| Tickets processed | Answered automatically | Escalated | Blocked by guardrails |
|---:|---:|---:|---:|
| 22 | 0 | 21 | 1 |

## Business

| First contact resolution | Answered automatically | Escalation rate | Mean response | Median response |
|---:|---:|---:|---:|---:|
| n/a | 0.0% | 100.0% | 0.191 s | 0.044 s |

First contact resolution counts a ticket only when it was answered automatically, its labels allow an automatic answer, and the reply cites a labelled article. Seconds from the system picking the ticket up to the reply being sent or the escalation being logged; a person's reply time after an escalation is not measured.

## Technical

Latency per ticket: median 0.044 s, 95th percentile 1.079 s; without time spent waiting for the provider's rate limit (NFR-01, target under 3 s at the 95th percentile): median 0.044 s, 95th percentile 0.113 s. By stage (median / 95th percentile, ms): classify 4.4 / 9.3, retrieve 32.8 / 85.6, route 1.9 / 2.6, generate 2.4 / 1076.9.

## Governance

Decisions logged: 53 (classification 22, routing 22, generation 9). Reconciliation with tickets processed: exact (22 tickets in the log, 22 processed).
Guardrail activations by type: {'injection': 1}. Private data detections: 0.
Routing rules applied: {'low_confidence': 3, 'answerable': 9, 'always_person': 4, 'billing_dispute': 1, 'injection': 1, 'no_text': 3, 'no_article': 1}. Model failures: {'model:unreachable': 3, 'model:paused': 6}. Internal errors: 0.
Drafts tidied before validation: none.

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
| not seen in development | 22 | 0.0% | n/a | n/a |

## Model usage

Requests 0, answered from cache 0, prompt tokens 0, completion tokens 0, waited for rate limits 3.0 s, retries after a rate limit 0, after a timeout or dropped connection 3, after a server error 0, failures 3, skipped while paused 6.
