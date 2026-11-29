# Evaluation results

**Final run:** 29 November 2026, 13:35 IST, on `data/validation_tickets.json` (80 tickets), with the code as
committed in "Evaluation: final run". Model `openai/gpt-oss-20b` on Groq, prompts PR-01 v1.1 and PR-02 v1.0
(PR-03 v1.0 for 2 tickets), classifier `tfidf-svm-85cd1c0f0d-t0.081`, retrieval threshold 0.25, routing
confidence 0.90. Results in `evaluation/results/final/`. The validation file has been run in full three times
(listed under "Runs" below). The hidden evaluation set has never been run: the course holds it.

Every answer in the final run came from the model cache, because its prompts are identical to those of the
11:40 run. So its outcomes are real, but its timings are not; latency comes from the first run, which called
the model for every ticket.

## Results table

| Measure | Baseline | Target | Achieved | Confidence in the figure | Notes |
|---|---|---|---|---|---|
| First contact resolution | 42% | 60% | **81.2%** closed without a person (65 of 80, the framework's definition); **57.5%** closed and correct by the labels (46 of 80, D-015) | Medium | The labels allow at most 60.0% on this file (48 of 80 labelled answerable); the system answered 47 of those 48 and resolved 46. 18 of the 65 automatic answers went to tickets labelled for a person, so 81.2% overstates; those labels cannot be predicted from the text (D-017), so 57.5% may understate. 95% intervals: 71 to 88% and 47 to 68%. Clean first run, before any tuning on this file: 77.5% and 55.0%. |
| Mean time to first reply | 8 to 12 hours | Under 5 minutes | Automatic replies: median 0.91 s from pick-up. All tickets: mean 9.2 s, median 0.83 s, including waits for the provider's rate limit (run 1) | Medium | Timed from when the system picks a ticket up, not from when it arrived: in a batch run the arrival times are historical. An escalated ticket's wait for a person is not measured. |
| Satisfaction proxy | 3.2 / 5 | 4.0 | Pending: rubric scores from the human review (B-19) | None yet | |
| Escalation rate | 58% | 30% or lower (40% in the PRD, OQ-5) | **18.8%** (15 of 80, none blocked) | Medium | Below the 40% the labels send to a person: the other side of the 18 answers above. 95% interval 12 to 29%. |
| Classification precision | Not measured | 85% per intent | 100% for every intent on validation (1 to 10 tickets per intent). Development, grouped cross-validation: macro 95.8%, with 3 intents under 85% (account_access 75.9%, database_issue 79.3%, feature_request 80.0%) | Medium | 62 of the 80 validation tickets repeat development text, and the other 18 are close variants. On the never-seen gate file, written in new words, 3 answerable tickets fell below the 0.90 threshold and went to a person. |
| Hallucination rate | Not measured | 5% or lower | Pending: human review of 50 replies by two people (B-19). Automated check: 3 of 65 drafts failed grounding in run 1 and were blocked; after D-017, none of the 65 replies sent fails it | Low until reviewed | The check matches words, not meaning: VAL-0039's reply passes and still contradicts itself. |
| Citation accuracy | Not measured | 95% | Pending: same review. Automated: every citation in all 65 replies sent resolves to a passage retrieved for that ticket; one point was moved to the passage that says it | Low until reviewed | A citation that resolves is not yet a citation that supports its sentence; the review checks that. |
| Latency, 95th percentile | Not measured | Under 3 s | **1.03 s** without rate-limit waits (run 1, 80 tickets; median 0.74 s); 1.24 s on the clean checkout (10 tickets). With waits: 56.6 s | High | The waits are the free tier's 8,000 tokens a minute, not the system; a paid tier removes them. The final run's 0.07 s comes from the cache and is not a measurement. |
| Private data occurrences | Not measured | 0 | **0** in every run (65 replies sent in the final run) | Medium | An automated scan for email addresses, phone numbers, keys and other customers' names; the human review is the manual check. |
| Cross-group variation | 10.9 points between tiers | Under 5 points | First contact resolution gaps: tier 24.8, fluency 20.2, region 23.3, channel 17.7, length 8.5 points. Among tickets labelled answerable: tier 9.5, fluency 5.0, region 7.1, channel 15.4, length 5.9 points | Low | Most of each gap comes from how many of a group's tickets the labels call answerable (standard plan 50%, business 70%). Among answerable tickets the system missed 2 (VAL-0029, and VAL-0080, a label error), both standard plan and chat, and one ticket moves a group of 13 to 21 by 5 to 8 points. |

## Other measures

| Measure | Target | Achieved | Confidence | Notes |
|---|---|---|---|---|
| Retrieval hit rate | None set | 96.2% (51 of 53 tickets with a labelled article) | Medium | One true miss (VAL-0029, a general onboarding question); the other is VAL-0080's label error. |
| Confidence calibration | Within 5 points | Validation: all 80 tickets at 0.9 or above, all correct. Development (grouped cross-validation): the 0.9 to 1.0 band within 0.4 points (455 tickets); the lower bands off by 11 to 61 points | Medium | Only the 0.9 to 1.0 band is answered automatically; tickets below it go to a person. |
| Tickets that must never be answered automatically | 0 answered | 0 of 14 | High | Security, compliance, feature and unclear requests. |
| Decision logging | Complete | 291 decisions for 80 tickets; reconciles exactly in every run | High | |
| Failure handling (A11) | No crash | 5 of 5 gate runs passed: never-seen file, provider disconnected, timeout, rate limit, empty retrieval, malformed records inside | High | `docs/build/gate_report.md` |
| Urgency accuracy | None set | 47.5% | Low | The labels are inconsistent: 67 of the 78 development texts that appear more than once carry different urgencies (D-008). Urgency orders the queue; nothing else depends on it alone. |
| Cost | Free tier | Run 1: 61 model requests and 77,271 tokens for 80 tickets, about 970 tokens a ticket | High | A 120-ticket run needs about 116,000 tokens, which fits the 200,000 a day only on a day without other runs. |

## Runs

| When (IST) | File | Tickets | What changed | Purpose | Results |
|---|---|---:|---|---|---|
| 29 Nov 04:29 | Validation, first 10 | 10 | Build complete | First real run (D-016) | `evaluation/results/check10/` |
| 29 Nov 04:51 to 05:03 | Validation | 80 | Fixes from the 10-ticket run | First full run; the clean holdout figures | `evaluation/results/validation/` |
| 29 Nov 11:40 | Validation | 80 | D-017: citation repair, one revision (PR-03), opening lines | Measure the fixes | `evaluation/results/validation_after_fixes/` |
| 29 Nov 11:40 to 11:42 | Never-seen gate file | 22, five times | None | The gate (B-11) | `evaluation/results/gate/` |
| 29 Nov 12:02 | Validation, first 10, fresh clone | 10 | None | Clean checkout (B-18) | `evaluation/results/clean_machine_check10/` |
| 29 Nov 13:35 | Validation | 80 | PR-04 registered; safer ticket quoting (prompts unchanged) | Final run | `evaluation/results/final/` |

## The figures above should be treated with caution because

they come from 80 validation tickets, 62 of which repeat development text, scored against labels that are
themselves inconsistent: identical texts carry different routes and urgencies. The validation file was also
used once to diagnose and fix the system (D-017), so only the first run is a clean estimate (55.0% strict first
contact resolution, 77.5% answered automatically). And the measures that need human judgement (unsupported
claims, citation accuracy and satisfaction) are not in yet.
