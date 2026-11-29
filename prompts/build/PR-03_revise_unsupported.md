# PR-03 Revise unsupported points (follow-up user message)

- ID: PR-03
- Version: 1.0
- Used by: `src/generate.py`, generation stage, after PR-01 and PR-02, at most once per ticket
- Requirements: FR-07 (grounded and cited), FR-08 (checked before release)
- Inputs: `{points}` (each point whose words are not in the passage it cites, with that passage's ID)
- Output: the whole JSON answer again, in the shape PR-01 describes
- Why it is written this way: in the first full validation run, the grounding check blocked three drafts. In
  each, most points were taken from the passages, and one or more were paraphrased too loosely or added advice
  the passages do not give (one told the customer they could cancel and restart an export, which no article
  says). This message gives the model one chance to restate such a point in a passage's own words or leave it
  out. It cannot weaken a check: the validator checks the new draft from scratch, and blocks it as before if it
  still fails (decision D-017).
- History: 1.0 (29 Nov 2026) first version.

## Prompt

These points do not match the passage they cite closely enough:
{points}

Send the whole JSON object again. For each of these points, either rewrite it in the words of the passage that says it and cite that passage, or leave it out. Do not add anything the passages do not say. If what is left does not answer the customer, set "can_answer" to false and give the reason.
