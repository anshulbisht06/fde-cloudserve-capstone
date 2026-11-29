# Prompt register

Every prompt the system uses lives in this folder as its own file, and gets a row here.
Change the version whenever the text changes, and say why in the change log.

- `build/` holds the prompts that run inside the system: the four that draft a reply. Escalation summaries
  are written by code (`src/routing.py`), not by the model.
- `evaluation/` is for prompts that judge output. It is empty on purpose: unsupported claims and citations are
  checked by code on every reply (`src/validate.py`) and by two people on a sample of 50 (B-19), not by a model
  judging its own kind of output.

The full register, with the specification of every requirement and the tests behind each, is the Stage 3
workbook (`workbooks/Stage_3_Prompt_Library.docx`).

| ID | Name and purpose | Category | Serves requirement | Version | File | Change log |
|---|---|---|---|---|---|---|
| PR-01 | Reply rules: the system prompt for drafting a first reply only from the passages, citing each point, declining when they do not answer, and never promising refunds, fixes or times | build | FR-07, FR-08, NFR-04 | 1.1 | `build/PR-01_reply_rules.md` | 1.0 (29 Nov 2026): first version; 1.1 (29 Nov 2026): keep the passage's wording and its way of writing numbers, after the first real run had a fair paraphrase blocked |
| PR-02 | Ticket and passages: the user message that carries the customer's text between markers and the retrieved passages with their IDs | build | FR-07, FR-08 | 1.0 | `build/PR-02_reply_ticket.md` | 1.0 (29 Nov 2026): first version |
| PR-03 | Revise unsupported points: a follow-up message, sent at most once per ticket, listing the points whose words are not in the passage they cite and asking for them to be restated in a passage's words or dropped | build | FR-07, FR-08 | 1.0 | `build/PR-03_revise_unsupported.md` | 1.0 (29 Nov 2026): first version, after the first full validation run (decision D-017) |
| PR-04 | Ask again for readable JSON: a fixed follow-up message, sent at most once per ticket, when the model's answer cannot be read as the JSON object that PR-01 asks for | build | FR-07 | 1.0 | `build/PR-04_retry_unreadable.md` | 1.0 (29 Nov 2026): the code's original retry message, moved into the library word for word |
