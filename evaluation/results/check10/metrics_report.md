# Metrics report

Run `run-20261128T225835Z` on `data/validation_tickets.json`: 10 tickets in 65.5 s (2026-11-28 22:58:32 UTC to 2026-11-28 22:59:38 UTC). Model `openai/gpt-oss-20b`, prompts PR-01 v1.0 + PR-02 v1.0, classifier `tfidf-svm-85cd1c0f0d-t0.081`. Thresholds: retrieval 0.25, routing confidence 0.9. Kill switch on: False.

## Volume

| Tickets processed | Answered automatically | Escalated | Blocked by guardrails |
|---:|---:|---:|---:|
| 10 | 5 | 4 | 1 |

## Business

| First contact resolution | Answered automatically | Escalation rate | Mean response | Median response |
|---:|---:|---:|---:|---:|
| 40.0% | 50.0% | 50.0% | 6.264 s | 0.925 s |

First contact resolution counts a ticket only when it was answered automatically, its labels allow an automatic answer, and the reply cites a labelled article. Seconds from the system picking the ticket up to the reply being sent or the escalation being logged; a person's reply time after an escalation is not measured.

## Technical

Latency per ticket: median 0.925 s, 95th percentile 48.302 s; without time spent waiting for the provider's rate limit (NFR-01, target under 3 s at the 95th percentile): median 0.925 s, 95th percentile 7.393 s. By stage (median / 95th percentile, ms): classify 6.1 / 7.3, retrieve 36.8 / 306.0, route 1.7 / 36.1, generate 4007.1 / 48260.9, validate 3.8 / 5.0.

Intent: accuracy 100.0%, macro precision 100.0%, macro recall 100.0%. Urgency accuracy 50.0%. Retrieval hit rate 100.0% (6 of 6 tickets with a labelled article got that article back from retrieval).

Routing against the labels: 80.0% of automatic answers went to tickets the labels allow; 80.0% of tickets labelled answerable were answered. Tickets that must not be answered automatically but were: 0.

| Intent | Tickets | Precision | Recall |
|---|---:|---:|---:|
| account_access | 1 | 100.0% | 100.0% |
| api_key_issue | 1 | 100.0% | 100.0% |
| api_usage_question | 1 | 100.0% | 100.0% |
| authentication_failure | 2 | 100.0% | 100.0% |
| billing_query | 1 | 100.0% | 100.0% |
| compliance_request | 1 | 100.0% | 100.0% |
| unclear_request | 3 | 100.0% | 100.0% |

Confidence against accuracy:

| Confidence | Tickets | Mean confidence | Accuracy | Gap |
|---|---:|---:|---:|---:|
| 0.9-1.0 | 10 | 100.0% | 100.0% | +0.0 |

## Governance

Decisions logged: 32 (classification 10, routing 10, generation 6, validation 6). Reconciliation with tickets processed: exact (10 tickets in the log, 10 processed).
Guardrail activations by type: {'grounding': 1}. Private data detections: 0.
Routing rules applied: {'answerable': 6, 'always_person': 4}. Model failures: none. Internal errors: 0.

## Fairness (first contact resolution by group; target: under 5 points apart)

- **customer tier**: business 50.0% (n=4, too small); standard 33.3% (n=6, too small). n/a.
- **language fluency**: fluent 50.0% (n=8, too small); non_fluent 0.0% (n=2, too small). n/a.
- **channel**: chat 25.0% (n=4, too small); docs_comment 33.3% (n=3, too small); email 50.0% (n=2, too small); forum 100.0% (n=1, too small). n/a.
- **region**: asia_pacific 75.0% (n=4, too small); europe 33.3% (n=3, too small); latin_america 0.0% (n=1, too small); north_america 0.0% (n=2, too small). n/a.
- **length**: long (120 characters or more) 100.0% (n=4, too small); short (under 120 characters) 0.0% (n=6, too small). n/a.

## Seen against new tickets

| Tickets | n | Answered automatically | First contact resolution | Intent accuracy |
|---|---:|---:|---:|---:|
| seen in development | 7 | 42.9% | 42.9% | 100.0% |
| not seen in development | 3 | 66.7% | 33.3% | 100.0% |

## Model usage

Requests 6, answered from cache 0, prompt tokens 5837, completion tokens 1462, waited for rate limits 46.7 s, failures 0, skipped while paused 0.

Label note: 0 tickets in this file are copies of a text whose other copies carry a different route label. No system that reads the text can match the labels on those tickets.
