# Architecture

The flow: **ingest → classify → retrieve → route → generate → validate**, with three concerns that run
across all of them: the decision log, monitoring, and a feedback loop for human corrections. Design choices,
and the alternatives considered, are recorded in `docs/decisions.md`. Requirement IDs (FR-, NFR-) refer to
`workbooks/Stage_2_PRD.docx`. This file grows as each component is built.

## Ingest (`src/ingest.py`) — FR-01

- `load_tickets(path)` reads a JSON list (or an object with a `tickets` list, a single ticket, or JSON
  Lines) and returns one `Ticket` per record, in file order, so tickets processed always reconcile with the
  file. A record that is not a ticket object becomes a `MALFORMED-n` placeholder rather than being dropped.
- `normalise(record)` gives every channel the same shape: ID, channel (`email`, `chat`, `docs_comment`,
  `forum`, or `unknown`), subject, body, received time in UTC, customer ID, name, tier, region and fluency.
  It accepts other spellings ("E-mail", "live chat"), cleans Unicode and invisible characters, drops quoted
  replies and signatures from email and speaker labels from chat, and cuts text over 4,000 characters.
- Whatever had to be repaired is listed in `Ticket.problems`. The original channel, subject and body are
  kept unchanged in `Ticket.original`.
- The dataset's labels and history go to `Ticket.gold`, used only to score the system. Nothing in the
  pipeline reads them.

## Knowledge base and search index (`src/corpus.py`, `src/index.py`) — FR-03, FR-04

- The 29 articles are split into 116 passages, one per section (decision D-005), with IDs such as
  `DOC-AUTH-001#resolution` that citations point to and that resolve back to the exact text.
- Four articles apply only to the Business and Enterprise plans. `Article.allowed_for(tier)` keeps them from
  standard-plan customers and from customers whose tier is unknown.
- `SearchIndex` embeds passages and questions with all-MiniLM-L6-v2 and stores them in Chroma at
  `CHROMA_PATH`, rebuilding automatically when the articles or the model change (decision D-006).
  `search(text, k)` returns the k nearest passages with their cosine similarity.
- Deciding which results are relevant enough to use, and applying the plan rule, belongs to retrieval
  (`src/retrieve.py`, next).
