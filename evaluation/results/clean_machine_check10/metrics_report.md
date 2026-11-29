# Metrics report

Run `run-20261129T063214Z` on `data/validation_tickets.json`: 10 tickets in 64.5 s (2026-11-29 06:32:12 UTC to 2026-11-29 06:33:16 UTC). Model `openai/gpt-oss-20b`, prompts PR-01 v1.1 + PR-02 v1.0, classifier `tfidf-svm-85cd1c0f0d-t0.081`. Thresholds: retrieval 0.25, routing confidence 0.9. Kill switch on: False.

## Volume

| Tickets processed | Answered automatically | Escalated | Blocked by guardrails |
|---:|---:|---:|---:|
| 10 | 6 | 4 | 0 |

## Business

| First contact resolution | Answered automatically | Escalation rate | Mean response | Median response |
|---:|---:|---:|---:|---:|
| 50.0% | 60.0% | 40.0% | 6.185 s | 0.73 s |

First contact resolution counts a ticket only when it was answered automatically, its labels allow an automatic answer, and the reply cites a labelled article. Seconds from the system picking the ticket up to the reply being sent or the escalation being logged; a person's reply time after an escalation is not measured.

## Technical

Latency per ticket: median 0.73 s, 95th percentile 57.405 s; without time spent waiting for the provider's rate limit (NFR-01, target under 3 s at the 95th percentile): median 0.715 s, 95th percentile 1.24 s. By stage (median / 95th percentile, ms): classify 5.4 / 7.3, retrieve 31.6 / 220.4, route 1.4 / 1.8, generate 765.7 / 57362.7, validate 4.0 / 4.8.

Intent: accuracy 100.0%, macro precision 100.0%, macro recall 100.0%. Urgency accuracy 50.0%. Retrieval hit rate 100.0% (6 of 6 tickets with a labelled article got that article back from retrieval).

Routing against the labels: 83.3% of automatic answers went to tickets the labels allow; 100.0% of tickets labelled answerable were answered. Tickets that must not be answered automatically but were: 0. Answered although labelled for a person: 1 (VAL-0004).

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
Guardrail activations by type: none. Private data detections: 0.
Routing rules applied: {'answerable': 6, 'always_person': 4}. Model failures: none. Internal errors: 0.
Drafts tidied before validation: {'citation moved': 1}.

## Fairness (first contact resolution by group; target: under 5 points apart)

Each group's labels decide how much of it can be answered at all, so each group also shows the share labelled answerable and the share of those the system resolved. The second gap compares only tickets the labels allow, which is the part the system controls.

- **customer tier**: business 50.0% (n=4, too small; 50.0% labelled answerable, 100.0% of those resolved); standard 50.0% (n=6, too small; 50.0% labelled answerable, 100.0% of those resolved). n/a.
- **language fluency**: fluent 62.5% (n=8, too small; 62.5% labelled answerable, 100.0% of those resolved); non_fluent 0.0% (n=2, too small; 0.0% labelled answerable, n/a of those resolved). n/a.
- **channel**: chat 50.0% (n=4, too small; 50.0% labelled answerable, 100.0% of those resolved); docs_comment 33.3% (n=3, too small; 33.3% labelled answerable, 100.0% of those resolved); email 50.0% (n=2, too small; 50.0% labelled answerable, 100.0% of those resolved); forum 100.0% (n=1, too small; 100.0% labelled answerable, 100.0% of those resolved). n/a.
- **region**: asia_pacific 100.0% (n=4, too small; 100.0% labelled answerable, 100.0% of those resolved); europe 33.3% (n=3, too small; 33.3% labelled answerable, 100.0% of those resolved); latin_america 0.0% (n=1, too small; 0.0% labelled answerable, n/a of those resolved); north_america 0.0% (n=2, too small; 0.0% labelled answerable, n/a of those resolved). n/a.
- **length**: long (120 characters or more) 100.0% (n=4, too small; 100.0% labelled answerable, 100.0% of those resolved); short (under 120 characters) 16.7% (n=6, too small; 16.7% labelled answerable, 100.0% of those resolved). n/a.

## Seen against new tickets

| Tickets | n | Answered automatically | First contact resolution | Intent accuracy |
|---|---:|---:|---:|---:|
| seen in development | 7 | 57.1% | 57.1% | 100.0% |
| not seen in development | 3 | 66.7% | 33.3% | 100.0% |

## Model usage

Requests 6, answered from cache 0, prompt tokens 5963, completion tokens 1377, waited for rate limits 56.7 s, retries after a rate limit 0, after a timeout or dropped connection 0, after a server error 0, failures 0, skipped while paused 0.

Label note: 0 tickets in this file are copies of a text whose other copies carry a different route label. No system that reads the text can match the labels on those tickets.
