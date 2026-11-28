# Design decisions

One entry per decision: what was chosen, what else was considered, and why. The report's architecture
section draws on this file.

## D-001 Model provider: Groq, with OpenRouter as an optional fallback

- **Chosen:** Groq's free tier, model `openai/gpt-oss-20b`, through its OpenAI-compatible API, with
  `reasoning_effort` set to `low`.
- **Considered:** OpenRouter free models (the pack's default), a local model, and `llama-3.1-8b-instant`,
  which Groq shut down for free accounts on 16 August 2026 (its recommended replacement is `gpt-oss-20b`).
- **Why:** a full validation run needs roughly 80–160 model calls. In November 2026 OpenRouter's free
  models allowed 50 requests a day on an account that has never bought credits, which cannot fit one run.
  Groq's rate-limits page listed 30 requests a minute, 1,000 a day, 8,000 tokens a minute and 200,000
  tokens a day for `gpt-oss-20b` (check the account's own Limits page). A local model would make the
  assessor install and run it too, which puts the gate at risk.
- **Consequence:** the daily token allowance is the limit to design around. Classification will not use
  the model, prompts stay short, reasoning effort stays low, and responses are cached so that re-runs cost
  nothing. The code reads the provider and model from `.env`, so switching is a configuration change.

## D-002 Embeddings: all-MiniLM-L6-v2 through Chroma's built-in ONNX runtime

- **Chosen:** Chroma's default embedding function, which runs all-MiniLM-L6-v2 with ONNX Runtime.
- **Considered:** `sentence-transformers` (the pack's choice).
- **Why:** it is the same model the brief specifies, without installing PyTorch. The environment installs
  in about 20 seconds and runs on every major platform, including Intel Macs.

## D-003 Python 3.11 and fully pinned dependencies

- **Chosen:** Python 3.11 (3.12 also tested); every package pinned in `requirements.txt`.
- **Why:** the pack's `requirements.txt` cannot be installed (conflicting pins, and versions with no builds
  for Python 3.12). The new file was resolved and checked for macOS (Intel and Apple Silicon), Linux and
  Windows, using prebuilt packages only. `onnxruntime` is held at 1.23.2, the last release with Intel-Mac
  builds (macOS 13 or newer).

## D-004 Decision log in SQLite

- **Chosen:** SQLite through Python's standard library.
- **Considered:** PostgreSQL.
- **Why:** nothing to install or run; the setup guide calls it entirely adequate at this scale.

## D-005 Passages: one per article section

- **Chosen:** each article is split at its `## ` headings into four passages (Symptoms, Common causes,
  Resolution, Notes), each embedded with the article title in front. A passage's ID is
  `<doc_id>#<section>`, for example `DOC-AUTH-001#resolution`, and citations use these IDs.
- **Considered:** one passage per whole article; fixed-size chunks of N characters.
- **Why:** all 29 articles share the same four-section layout, so sections are the natural unit. A whole
  numbered resolution always stays in one passage (the Dataset Guide warns that splitting a resolution
  sequence breaks it), while a customer's description of a problem can still match the Symptoms passage
  directly. Fixed-size chunks would cut steps in half and make citations point at fragments. The longest
  passage is about 111 words, well inside the embedding model's 256-token limit, so nothing is truncated.
- **Consequence:** 116 passages. Retrieval can return a whole article by gathering its passages, and every
  citation resolves to exact article text.

## D-006 Search index: our own embeddings in a persistent Chroma collection

- **Chosen:** the code embeds passages and questions itself with all-MiniLM-L6-v2 (ONNX Runtime, CPU only)
  and stores the vectors in a Chroma collection on disk, compared by cosine similarity. The collection
  records a fingerprint of the passages and the model, and is rebuilt automatically when either changes.
- **Considered:** letting Chroma embed through its own embedding-function setting; an in-memory index
  rebuilt on every run.
- **Why:** embedding in our code keeps one model for passages and questions and lets the tests use a small
  stand-in embedder, so the test suite and CI never download the 80 MB model. CPU only means the same text
  always gives the same vector, which keeps routing repeatable (A5). The fingerprint means a fresh checkout
  builds its index on first use without a separate step to remember, and a changed article is never
  searched through a stale index.
