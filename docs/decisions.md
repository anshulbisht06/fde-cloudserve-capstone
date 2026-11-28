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

## D-007 Intent classifier: TF-IDF with a linear SVM, confidence calibrated on held-out texts

- **Chosen:** subject and body as TF-IDF features (word pairs and character fragments of 3–5 letters), a
  linear support vector machine trained on the 500 development tickets, and a softmax over its scores whose
  temperature is fitted on held-out texts during training, so confidence matches accuracy.
- **Considered:** logistic regression on the same features (92.0% accuracy on held-out texts, five intents
  under 85% precision, and badly under-confident: tickets scored at 0.23 were right 71% of the time); body
  text only (80% accuracy); asking the language model to classify (spends the free-tier token allowance on
  every ticket and is slower).
- **Why:** on texts held out from training (all copies of a text held out together, since the 500 tickets
  contain only 215 distinct texts) the SVM is right 95.0% of the time with 95.8% average precision, and
  100% on the 80 validation tickets. After calibration, the 455 of 500 held-out tickets with confidence of
  0.9 or more were right 99.3% of the time. It trains in a few seconds when the program starts, costs nothing,
  and gives the same answer every time. Evidence: `docs/build/classifier_evaluation.md`.
- **Consequence:** three intents stay under 85% precision on held-out texts: account_access (76%),
  database_issue (79%) and feature_request (80%). Most of the confusions land on intents that go to a person
  anyway (compliance read as feature request, database read as security), which is the safe direction. The
  routing threshold is set on this calibrated confidence.

## D-008 Urgency: the intent's most common urgency, never a safety decision on its own

- **Chosen:** urgency is the most common urgency among development tickets of the predicted intent, with
  that urgency's share as its confidence. Words that signal urgency (urgent, outage, production, everyone,
  revenue) are reported separately as `urgency_cues`.
- **Considered:** a text classifier for urgency (46% accuracy on held-out texts); a model on intent plus
  urgency words (50%).
- **Why:** the urgency labels do not follow from the text. Of the 78 development texts that appear more than
  once, 67 carry different urgencies on different copies, and urgency does not follow the customer, tier,
  channel, region or time either. Nothing beats the intent's most common urgency (55% on development, 48% on
  validation, against 45% and 44% for always answering 'medium').
- **Consequence:** the labelled routing rule escalates answerable performance and database tickets when their
  urgency is high (15 of the 35 such development tickets), and no reading of the text can tell those apart.
  How routing treats these tickets is decided in the routing step and recorded there. FR-02 and FR-06 change
  accordingly (PRD revision, Stage 5).

## D-009 Plan-restricted articles: used with a plan note, not withheld (changes FR-04)

- **Chosen:** articles that apply only to the Business and Enterprise plans stay available to every customer.
  When one is used for a standard-plan customer, or one whose plan is unknown, the reply says the feature is
  part of the Business and Enterprise plans.
- **Considered:** withholding those articles from standard-plan customers, as FR-04 in PRD 1.0 said.
- **Why:** the labels and the senior agents' reference answers use these articles for standard-plan
  customers: 22 of the 31 standard-plan development tickets that point to one are labelled for an automatic
  reply, and none of the reference answers mentions the plan. Customer records are also unreliable (150 of
  220 customer IDs carry more than one name), so the tier alone should not hide an answer. Withholding would
  have turned about 22 correct answers per 500 tickets into escalations. The note keeps the reply honest about
  what the customer's plan includes.
- **Consequence:** FR-04 is rewritten in PRD 1.1, a substantive change for the Stage 5 revision log.
