# Metrics report

Run `run-20261128T232112Z` on `data/validation_tickets.json`: 80 tickets in 738.0 s (2026-11-28 23:21:09 UTC to 2026-11-28 23:33:27 UTC). Model `openai/gpt-oss-20b`, prompts PR-01 v1.1 + PR-02 v1.0, classifier `tfidf-svm-85cd1c0f0d-t0.081`. Thresholds: retrieval 0.25, routing confidence 0.9. Kill switch on: False.

## Volume

| Tickets processed | Answered automatically | Escalated | Blocked by guardrails |
|---:|---:|---:|---:|
| 80 | 62 | 15 | 3 |

## Business

| First contact resolution | Answered automatically | Escalation rate | Mean response | Median response |
|---:|---:|---:|---:|---:|
| 55.0% | 77.5% | 22.5% | 9.191 s | 0.827 s |

First contact resolution counts a ticket only when it was answered automatically, its labels allow an automatic answer, and the reply cites a labelled article. Seconds from the system picking the ticket up to the reply being sent or the escalation being logged; a person's reply time after an escalation is not measured.

## Technical

Latency per ticket: median 0.827 s, 95th percentile 56.627 s; without time spent waiting for the provider's rate limit (NFR-01, target under 3 s at the 95th percentile): median 0.738 s, 95th percentile 1.029 s. By stage (median / 95th percentile, ms): classify 5.9 / 7.2, retrieve 38.0 / 44.6, route 1.5 / 2.3, generate 857.3 / 57101.3, validate 3.5 / 5.9.

Intent: accuracy 100.0%, macro precision 100.0%, macro recall 100.0%. Urgency accuracy 47.5%. Retrieval hit rate 96.2% (51 of 53 tickets with a labelled article got that article back from retrieval).

Routing against the labels: 72.6% of automatic answers went to tickets the labels allow; 93.8% of tickets labelled answerable were answered. Tickets that must not be answered automatically but were: 0.

| Intent | Tickets | Precision | Recall |
|---|---:|---:|---:|
| account_access | 4 | 100.0% | 100.0% |
| api_key_issue | 6 | 100.0% | 100.0% |
| api_usage_question | 4 | 100.0% | 100.0% |
| authentication_failure | 3 | 100.0% | 100.0% |
| billing_query | 10 | 100.0% | 100.0% |
| compliance_request | 1 | 100.0% | 100.0% |
| configuration_help | 3 | 100.0% | 100.0% |
| data_export | 1 | 100.0% | 100.0% |
| data_residency | 6 | 100.0% | 100.0% |
| database_issue | 1 | 100.0% | 100.0% |
| deployment_failure | 5 | 100.0% | 100.0% |
| feature_request | 3 | 100.0% | 100.0% |
| integration_help | 3 | 100.0% | 100.0% |
| onboarding | 4 | 100.0% | 100.0% |
| performance_degradation | 3 | 100.0% | 100.0% |
| quota_or_overage | 2 | 100.0% | 100.0% |
| rate_limit | 1 | 100.0% | 100.0% |
| rollback_request | 6 | 100.0% | 100.0% |
| security_incident | 4 | 100.0% | 100.0% |
| sso_configuration | 1 | 100.0% | 100.0% |
| unclear_request | 6 | 100.0% | 100.0% |
| webhook_issue | 3 | 100.0% | 100.0% |

Confidence against accuracy:

| Confidence | Tickets | Mean confidence | Accuracy | Gap |
|---|---:|---:|---:|---:|
| 0.9-1.0 | 80 | 100.0% | 100.0% | -0.0 |

## Governance

Decisions logged: 291 (classification 80, routing 80, generation 66, validation 65). Reconciliation with tickets processed: exact (80 tickets in the log, 80 processed).
Guardrail activations by type: {'grounding': 3}. Private data detections: 0.
Routing rules applied: {'answerable': 66, 'always_person': 14}. Model failures: none. Internal errors: 0.

## Fairness (first contact resolution by group; target: under 5 points apart)

- **customer tier**: business 70.0% (n=30); enterprise 75.0% (n=8, too small); standard 40.5% (n=42). gap 29.5 points, **over target**.
- **language fluency**: fluent 59.0% (n=61); non_fluent 42.1% (n=19). gap 16.9 points, **over target**.
- **channel**: chat 50.0% (n=22); docs_comment 50.0% (n=16); email 64.5% (n=31); forum 45.5% (n=11). gap 19.0 points, **over target**.
- **region**: asia_pacific 66.7% (n=21); europe 56.0% (n=25); latin_america 42.9% (n=7, too small); north_america 48.1% (n=27). gap 18.6 points, **over target**.
- **length**: long (120 characters or more) 56.6% (n=53); short (under 120 characters) 51.9% (n=27). gap 4.7 points, within target.

## Seen against new tickets

| Tickets | n | Answered automatically | First contact resolution | Intent accuracy |
|---|---:|---:|---:|---:|
| seen in development | 62 | 75.8% | 61.3% | 100.0% |
| not seen in development | 18 | 83.3% | 33.3% | 100.0% |

## Model usage

Requests 61, answered from cache 5, prompt tokens 61847, completion tokens 15424, waited for rate limits 685.0999999999998 s, failures 0, skipped while paused 0.

Label note: 4 tickets in this file are copies of a text whose other copies carry a different route label. No system that reads the text can match the labels on those tickets.
