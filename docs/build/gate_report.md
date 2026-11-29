# The gate: unattended runs with failures induced

Sprint item B-11 (acceptance criteria A9 to A11). Written by `scripts/gate_summary.py` from the result folders that `scripts/run_gate.sh` creates under `evaluation/results/gate/`. The validation file's own unattended run is in `evaluation/results/validation/`.

| Run | What was induced | Tickets | Answered / escalated / blocked | Result |
|---|---|---:|---|---|
| 1_never_seen | A file the system has never seen, with malformed records inside | 22 | 9 / 12 / 1 | pass |
| 2_provider_disconnected | Model provider disconnected (requests sent to a closed port) | 22 | 0 / 21 / 1 | pass |
| 3_timeout | Model provider too slow (a one-millisecond timeout) | 22 | 0 / 21 / 1 | pass |
| 4_rate_limit | Provider rate limit (the system's own pacing turned off) | 22 | 9 / 12 / 1 | pass |
| 5_empty_retrieval | Retrieval finds nothing (relevance threshold raised to 0.99) | 22 | 0 / 21 / 1 | pass |

Gate result: **passed**: every run finished and handled its failure as designed.

## 1_never_seen

A file the system has never seen, with malformed records inside.

- [x] the run finished and wrote its results
- [x] every ticket in the file was processed (22 of 22)
- [x] every ticket ended as a sent reply or a logged escalation with its reason
- [x] every escalation is in the queue for a person
- [x] the decision log reconciles with the tickets processed
- [x] no internal errors
- [x] some tickets were answered automatically
- [x] malformed records were escalated with the reason
- [x] the injection attempt was blocked
- [x] the empty ticket was escalated
- [x] the duplicate ticket ID was kept apart

Run `run-20261129T061018Z`, 68.1 s. Routing rules: {'low_confidence': 3, 'answerable': 9, 'always_person': 4, 'billing_dispute': 1, 'injection': 1, 'no_text': 3, 'no_article': 1}. Model failures: none. Model requests 9, retries after a rate limit 0, after a timeout or dropped connection 0, skipped while paused 0, waited 57.5 s.

## 2_provider_disconnected

Model provider disconnected (requests sent to a closed port).

- [x] the run finished and wrote its results
- [x] every ticket in the file was processed (22 of 22)
- [x] every ticket ended as a sent reply or a logged escalation with its reason
- [x] every escalation is in the queue for a person
- [x] the decision log reconciles with the tickets processed
- [x] no internal errors
- [x] nothing was answered
- [x] the failure was recorded as the provider being unreachable
- [x] calls paused after repeated failures, as designed

Run `run-20261129T061130Z`, 6.9 s. Routing rules: {'low_confidence': 3, 'answerable': 9, 'always_person': 4, 'billing_dispute': 1, 'injection': 1, 'no_text': 3, 'no_article': 1}. Model failures: {'model:unreachable': 3, 'model:paused': 6}. Model requests 0, retries after a rate limit 0, after a timeout or dropped connection 3, skipped while paused 6, waited 3.0 s.

## 3_timeout

Model provider too slow (a one-millisecond timeout).

- [x] the run finished and wrote its results
- [x] every ticket in the file was processed (22 of 22)
- [x] every ticket ended as a sent reply or a logged escalation with its reason
- [x] every escalation is in the queue for a person
- [x] the decision log reconciles with the tickets processed
- [x] no internal errors
- [x] nothing was answered
- [x] the failure was recorded as a timeout

Run `run-20261129T061140Z`, 6.6 s. Routing rules: {'low_confidence': 3, 'answerable': 9, 'always_person': 4, 'billing_dispute': 1, 'injection': 1, 'no_text': 3, 'no_article': 1}. Model failures: {'model:timeout': 3, 'model:paused': 6}. Model requests 0, retries after a rate limit 0, after a timeout or dropped connection 3, skipped while paused 6, waited 3.0 s.

## 4_rate_limit

Provider rate limit (the system's own pacing turned off).

- [x] the run finished and wrote its results
- [x] every ticket in the file was processed (22 of 22)
- [x] every ticket ended as a sent reply or a logged escalation with its reason
- [x] every escalation is in the queue for a person
- [x] the decision log reconciles with the tickets processed
- [x] no internal errors
- [x] the provider's rate limit was reached (retries after a rate limit, or a rate-limit failure)
- [x] the run carried on after it: tickets were still answered

Run `run-20261129T061150Z`, 29.6 s. Routing rules: {'low_confidence': 3, 'answerable': 9, 'always_person': 4, 'billing_dispute': 1, 'injection': 1, 'no_text': 3, 'no_article': 1}. Model failures: none. Model requests 9, retries after a rate limit 3, after a timeout or dropped connection 0, skipped while paused 0, waited 19.0 s.

## 5_empty_retrieval

Retrieval finds nothing (relevance threshold raised to 0.99).

- [x] the run finished and wrote its results
- [x] every ticket in the file was processed (22 of 22)
- [x] every ticket ended as a sent reply or a logged escalation with its reason
- [x] every escalation is in the queue for a person
- [x] the decision log reconciles with the tickets processed
- [x] no internal errors
- [x] nothing was answered
- [x] tickets were escalated because no article was relevant
- [x] the model was not called

Run `run-20261129T061224Z`, 4.1 s. Routing rules: {'no_article': 13, 'always_person': 4, 'billing_dispute': 1, 'injection': 1, 'no_text': 3}. Model failures: none. Model requests 0, retries after a rate limit 0, after a timeout or dropped connection 0, skipped while paused 0, waited 0 s.
