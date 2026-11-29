# Metrics report

Run `run-20261129T061005Z` on `data/validation_tickets.json`: 80 tickets in 8.4 s (2026-11-29 06:10:02 UTC to 2026-11-29 06:10:10 UTC). Model `openai/gpt-oss-20b`, prompts PR-01 v1.1 + PR-02 v1.0, classifier `tfidf-svm-85cd1c0f0d-t0.081`. Thresholds: retrieval 0.25, routing confidence 0.9. Kill switch on: False.

## Volume

| Tickets processed | Answered automatically | Escalated | Blocked by guardrails |
|---:|---:|---:|---:|
| 80 | 65 | 15 | 0 |

## Business

| First contact resolution | Answered automatically | Escalation rate | Mean response | Median response |
|---:|---:|---:|---:|---:|
| 57.5% | 81.2% | 18.8% | 0.068 s | 0.044 s |

First contact resolution counts a ticket only when it was answered automatically, its labels allow an automatic answer, and the reply cites a labelled article. Seconds from the system picking the ticket up to the reply being sent or the escalation being logged; a person's reply time after an escalation is not measured.

## Technical

Latency per ticket: median 0.044 s, 95th percentile 0.06 s; without time spent waiting for the provider's rate limit (NFR-01, target under 3 s at the 95th percentile): median 0.044 s, 95th percentile 0.06 s. By stage (median / 95th percentile, ms): classify 4.5 / 6.0, retrieve 30.1 / 44.1, route 1.4 / 1.9, generate 2.5 / 3.2, validate 2.5 / 3.4.

Intent: accuracy 100.0%, macro precision 100.0%, macro recall 100.0%. Urgency accuracy 47.5%. Retrieval hit rate 96.2% (51 of 53 tickets with a labelled article got that article back from retrieval).

Routing against the labels: 72.3% of automatic answers went to tickets the labels allow; 97.9% of tickets labelled answerable were answered. Tickets that must not be answered automatically but were: 0. Answered although labelled for a person: 18 (VAL-0004, VAL-0014, VAL-0016, VAL-0022, VAL-0024, VAL-0025, VAL-0026, VAL-0034, VAL-0037, VAL-0038, VAL-0046, VAL-0051, VAL-0055, VAL-0060, VAL-0066, VAL-0070, VAL-0071, VAL-0072).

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
Guardrail activations by type: none. Private data detections: 0.
Routing rules applied: {'answerable': 66, 'always_person': 14}. Model failures: none. Internal errors: 0.
Drafts tidied before validation: {'citation moved': 1, 'revised once': 2, 'line replaced': 1, 'revised and then sent': 2}.

## Fairness (first contact resolution by group; target: under 5 points apart)

Each group's labels decide how much of it can be answered at all, so each group also shows the share labelled answerable and the share of those the system resolved. The second gap compares only tickets the labels allow, which is the part the system controls.

- **customer tier**: business 70.0% (n=30; 70.0% labelled answerable, 100.0% of those resolved); enterprise 75.0% (n=8, too small; 75.0% labelled answerable, 100.0% of those resolved); standard 45.2% (n=42; 50.0% labelled answerable, 90.5% of those resolved). gap 24.8 points, **over target**; among tickets labelled answerable, gap 9.5 points, **over target**.
- **language fluency**: fluent 62.3% (n=61; 65.6% labelled answerable, 95.0% of those resolved); non_fluent 42.1% (n=19; 42.1% labelled answerable, 100.0% of those resolved). gap 20.2 points, **over target**; among tickets labelled answerable, gap 5.0 points, **over target**.
- **channel**: chat 50.0% (n=22; 59.1% labelled answerable, 84.6% of those resolved); docs_comment 50.0% (n=16; 50.0% labelled answerable, 100.0% of those resolved); email 67.7% (n=31; 67.7% labelled answerable, 100.0% of those resolved); forum 54.5% (n=11; 54.5% labelled answerable, 100.0% of those resolved). gap 17.7 points, **over target**; among tickets labelled answerable, gap 15.4 points, **over target**.
- **region**: asia_pacific 71.4% (n=21; 71.4% labelled answerable, 100.0% of those resolved); europe 60.0% (n=25; 64.0% labelled answerable, 93.8% of those resolved); latin_america 42.9% (n=7, too small; 42.9% labelled answerable, 100.0% of those resolved); north_america 48.1% (n=27; 51.9% labelled answerable, 92.9% of those resolved). gap 23.3 points, **over target**; among tickets labelled answerable, gap 7.1 points, **over target**.
- **length**: long (120 characters or more) 60.4% (n=53; 64.2% labelled answerable, 94.1% of those resolved); short (under 120 characters) 51.9% (n=27; 51.9% labelled answerable, 100.0% of those resolved). gap 8.5 points, **over target**; among tickets labelled answerable, gap 5.9 points, **over target**.

## Seen against new tickets

| Tickets | n | Answered automatically | First contact resolution | Intent accuracy |
|---|---:|---:|---:|---:|
| seen in development | 62 | 80.6% | 64.5% | 100.0% |
| not seen in development | 18 | 83.3% | 33.3% | 100.0% |

## Model usage

Requests 2, answered from cache 66, prompt tokens 2709, completion tokens 458, waited for rate limits 0 s, retries after a rate limit 0, after a timeout or dropped connection 0, after a server error 0, failures 0, skipped while paused 0.

Label note: 4 tickets in this file are copies of a text whose other copies carry a different route label. No system that reads the text can match the labels on those tickets.
