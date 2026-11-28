# AI-use log

The course requires every use of AI tools to be declared, and any code not written by me to be attributed.
This log feeds the AI-use declaration in the report. Fill in the last column yourself.

| Date | Tool | What it helped with | What I checked, changed or overrode |
|---|---|---|---|
| 2026-11-26 | Claude (Anthropic) | Summarised the capstone pack; profiled the datasets (counts, outcomes by segment); found that the supplied `requirements.txt` cannot be installed | |
| 2026-11-26 | Claude (Anthropic) | Produced the pinned `requirements.txt` (tested on Python 3.11 and 3.12 for macOS, Linux and Windows), the repository skeleton, `src/config.py`, `src/llm.py`, `scripts/check_model.py`, `tests/test_setup.py` and the CI workflow | |
| 2026-11-26 | Claude (Anthropic) | Switched the default model to `openai/gpt-oss-20b` after Groq's 404 for `llama-3.1-8b-instant`; added reasoning settings, `scripts/list_models.py` and tests | |
| 2026-11-27 | Claude (Anthropic) | Wrote `scripts/discovery_stats.py` and its tests: counts and tables for the Stage 1 workbook (headline figures, outcomes by group, volume against time, data-quality checks) | |
| 2026-11-27 | Claude (Anthropic) | Filled the factual columns of Stage 1 workbook sections 2, 3 and 5 (figures and their sources) from `docs/discovery/ticket_stats.md`; the judgement columns were left for me | |
| 2026-11-28 | Claude (Anthropic) | Drafted the five rows of the Stage 1 "Where the accounts disagree" table (claims from the transcripts, figures from `docs/discovery/ticket_stats.md`, and what follows) | |
| 2026-11-28 | Claude (Anthropic) | Drafted the Stage 1 per-person interview table and the "What nobody said" table from the transcripts and `docs/discovery/ticket_stats.md` | |
| 2026-11-28 | Claude (Anthropic) | Drafted the "What surprised you" column of Stage 1 section 2, comparing each figure with the interviews and the brief | |
| 2026-11-28 | Claude (Anthropic) | Drafted Stage 1 section 3: the "Why the two differ" column for the seven highest-effort ticket types (figures checked against the development data) and the six-step table of how Sofia works a ticket; per-step minutes are partly estimates | |
| 2026-11-28 | Claude (Anthropic) | Drafted Stage 1 section 4: the eight success measures (who watches each, current value, target, confidence) from the brief, the interviews and the development data, and the three sentence-test answers | |
| 2026-11-28 | Claude (Anthropic) | Drafted the Stage 1 section 5 initial risk register: the four printed risks plus seven more, with likelihood, impact, who is affected and first prevention ideas, drawn from the interviews, the brief and the development data | |
| 2026-11-28 | Claude (Anthropic) | Entered my 27–28 Nov effort-log rows: section 1 hours as I gave them (90 minutes at most), the other hours estimated from my commit times | |
| 2026-11-28 | Claude (Anthropic) | Reviewed my section 6 problem statement against the data and transcripts and listed issues; restored the workbook layout after TextEdit flattened it (my section 6 text moved word for word, sections 1–5 unchanged) | |
| 2026-11-28 | Claude (Anthropic) | Corrected its own drafts after the section 6 review: section 4 sentence test (first-reply and wrong-answer wording, now using the brief's 5% and 95% limits) and the billing claim in the section 5 risk register | |
| 2026-11-28 | Claude (Anthropic) | At my request, made 15 factual corrections to my section 6 problem statement (escalations avoidable "a third to a half", first-reply and wrong-answer targets, billing disputes, outsourcing, Sofia's queue, enterprise agreement, waiting bands, sample baselines); my wording otherwise kept. Also corrected the errors in its own section 1 and 2 drafts that fed them (outsourcing, Sofia's queue, "better" vs "different" enterprise agreement) | |
| 2026-11-28 | Claude (Anthropic) | Drafted Stage 2 PRD version 1.0 (`workbooks/Stage_2_PRD.docx`) from the Stage 1 workbook: users, 17 functional and 10 non-functional requirements with evidence and acceptance checks, scope, assumptions, success measures and 8 open questions; computed the first-contact ceilings behind OQ-1 and OQ-2 from the data | |
| 2026-11-28 | Claude (Anthropic) | Drafted the Stage 4 sprint plan (`workbooks/Stage_4_Sprint_Plan.docx`) on the real 26–30 Nov schedule: capacity, 22-item backlog with estimates, priorities, dependencies and definitions of done, day plans, cut order and the first daily check-in | |
| 2026-11-28 | Claude (Anthropic) | Wrote ingest (`src/ingest.py`), the knowledge-base passages (`src/corpus.py`) and the search index (`src/index.py`) with their tests (`tests/test_ingest.py`, `tests/test_corpus.py`, `tests/test_index.py`, `tests/conftest.py`), the check scripts `scripts/show_ingest.py` and `scripts/build_index.py`, decisions D-005 and D-006, the architecture notes and the README sections for backlog items B-02 and B-03 | |
