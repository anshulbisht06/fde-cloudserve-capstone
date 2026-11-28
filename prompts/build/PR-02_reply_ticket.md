# PR-02 Ticket and passages (user message)

- ID: PR-02
- Version: 1.0
- Used by: `src/generate.py`, generation stage, together with PR-01
- Requirements: FR-07, FR-08
- Inputs: `{channel}`, `{subject}`, `{body}`, `{passages}` (each as `[passage ID] title, section` and its text),
  `{max_points}`
- Output: the model's JSON answer, in the shape PR-01 describes
- Why it is written this way: the customer's text sits between fixed markers so that instructions inside it
  read as quoted material (risk: ticket text manipulates the system). Passages carry their IDs in square
  brackets, the exact form the model must cite.

## Prompt

A customer wrote this through {channel}. Everything between the markers is the customer's own text:
<<<TICKET
Subject: {subject}
{body}
TICKET>>>

Documentation passages you may use:
{passages}

Reply with the JSON object described in your rules, with at most {max_points} points.
