# PR-04 Ask again for readable JSON (follow-up user message)

- ID: PR-04
- Version: 1.0
- Used by: `src/generate.py`, generation stage, after PR-01 and PR-02, at most once per ticket, and only when
  the model's answer cannot be read as the JSON object that PR-01 asks for
- Requirements: FR-07 (a reply that does not parse into the defined structure is escalated, not sent)
- Inputs: none; fixed text
- Output: the JSON object that PR-01 describes, and nothing else
- Why it is written this way: the reply is assembled by code from the model's JSON, so an answer that cannot be
  read cannot be checked or sent. The model gets one plain request for the same object. If the second answer
  still cannot be read, the ticket goes to a person with the reason "unparseable". This text first lived in the
  code; it moved here unchanged on 29 Nov 2026 so that every prompt the system sends is in the library.
- History: 1.0 (29 Nov 2026) first version, the code's original retry message moved into the library word for
  word.

## Prompt

That was not a single JSON object in the required shape. Reply again with only the JSON object, nothing before or after it.
