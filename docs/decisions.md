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

## D-010 Retrieval threshold: 0.25

- **Chosen:** an article is used only if its best passage has a cosine similarity of at least 0.25 to the ticket.
- **Considered:** 0.16 (just above every off-topic question), 0.39 (the best balance between keeping answerable
  tickets and dropping unanswerable ones), 0.45 (keeps 97% of correct retrievals).
- **Why:** from `python -m scripts.tune_retrieval` with the real model (`docs/build/retrieval_tuning.md`). Every
  off-topic question scored 0.154 or less, and every development ticket with a labelled article scored 0.302 or
  more, so 0.25 leaves a margin on both sides and loses none of the correct retrievals (94.1% of answerable
  development tickets get a labelled article among the two returned; 96.2% on validation, 100% on validation
  texts not seen in development). Tickets the labels call unanswerable look just like answerable ones to the
  search (median best similarity 0.635 against 0.644): they ask about real product topics. A higher threshold
  would drop correct answers without separating them; telling those apart is the job of routing and of the
  model's own judgement that the passages do not answer the question.
- **Consequence:** retrieval rejects off-topic text and a few unclear requests; everything else on-topic reaches
  routing.

## D-011 Routing confidence threshold: 0.90

- **Chosen:** a ticket goes to a person when the classifier's confidence in its intent is below 0.90.
- **Considered:** 0.80 (the PRD's placeholder), 0.95.
- **Why:** on development texts held out from training, 91.0% of tickets reach 0.90 and 99.3% of those are right;
  at 0.80, 92.6% reach it but only 98.1% are right, nearly three times the errors for 1.6 more points of
  automation. At 0.95 accuracy rises to 100%, but two points fewer tickets reach the threshold (89.0% against
  91.0%), and 99.3% is already close. Marcus would rather the system said nothing than something wrong. The setting is now called
  `ROUTING_MIN_CONFIDENCE`, so an old `CONFIDENCE_THRESHOLD` left in a `.env` file cannot override it.
- **Consequence:** about 10% of answerable tickets with unusual wording go to a person.

## D-012 Data-location questions and billing disputes (resolves OQ-1 and OQ-2)

- **Chosen:** data-location questions are answered automatically when the other rules allow, and every such reply
  offers written confirmation from a specialist. Billing questions are answered; a ticket that demands a refund,
  chargeback or credit, or calls itself a dispute, goes to a person, and the commitments guardrail blocks any
  reply that promises a refund or credit.
- **Considered:** sending every data-location question to a person, as Daniel asked and PRD 1.0 assumed; sending
  every billing question to a person.
- **Why:** the labels mark 21 of the 29 development data-location tickets safe to answer, and the senior agents'
  reference answers for these tickets answer them from the documentation. Sending all of them to a person would
  cut the highest reachable first contact resolution from 62.2% to 58.0% (56.2% on validation), below the 60%
  target. Daniel's concern, that an error becomes a compliance problem, is met by the offer of a specialist's
  written confirmation and by the grounding check. For billing, identical texts carry both labels (the same
  "charges for a service I do not believe we use" is labelled safe on some copies and for a person on others),
  so a dispute cannot be told from its wording; explicit refund or dispute language can.
- **Consequence:** FR-06 changes in PRD 1.1 (Stage 5 revision log). If Marcus decides otherwise, adding
  `data_residency` to `ALWAYS_PERSON` in `src/routing.py` restores Daniel's rule.

## D-013 Performance and database tickets: a person when the customer signals an incident

- **Chosen:** answerable performance and database tickets are answered automatically, unless the customer uses
  words that signal an incident (urgent, outage, production, all our users, lost revenue), in which case a person
  takes them.
- **Considered:** sending all of them to a person; following the predicted urgency.
- **Why:** the labels send these tickets to a person when their urgency is high (15 of the 35 answerable
  development tickets), but urgency cannot be read from the text (D-008), and the predicted urgency would simply
  send every performance ticket and no database ticket to a person. Sending all of them would cost about four
  points of first contact resolution. A customer who says production is down is telling us it is an incident.
- **Consequence:** some tickets the labels send to a person will be answered (about 15 per 500 in development);
  the metrics report counts them, and none of them is a must-not-auto-respond ticket.

## D-014 Orchestration, reply assembly and guardrails

- **Chosen:** a LangGraph graph (classify, retrieve, route, generate, validate, send or escalate) processes one
  ticket at a time and writes every decision to a SQLite decision log, one database per run, exported to JSON
  Lines. The model returns only facts with their sources, as JSON; code assembles the reply, so citations, the
  plan note, the data-location offer and the automated-reply label are always present. Guardrails are rules in
  code (`src/validate.py`), not a second model call. Instructions slipped into a ticket are blocked before the
  model is called.
- **Considered:** a plain Python function chain; free-text replies from the model; checking grounding with a second
  model call ("LLM as judge").
- **Why:** LangGraph is the orchestration the brief names, and the graph makes the branches (answer, escalate,
  block) explicit and testable. Assembling the reply in code means the model cannot drop a citation or the label.
  A second model call per reply would double token use: about 72 replies at roughly 3,000 tokens is more than
  the free tier's 200,000 tokens a day allows for a 120-ticket run plus a rehearsal. The rule-based grounding
  check (most content words of each point, and every number in it, must appear in the cited passage) is
  repeatable and free; human review of a sample measures what it misses (NFR-03).
- **Consequence:** an unusual but correct paraphrase can be blocked by the grounding check; the metrics report
  counts blocks by type so this is visible.

## D-015 First contact resolution is counted strictly

- **Chosen:** in the metrics report, a ticket counts as resolved at first contact only if it was answered
  automatically, its labels say it could be answered automatically, and the reply cites a labelled article.
  The plain share answered automatically is reported next to it.
- **Considered:** counting every automatic answer as a resolution.
- **Why:** an answer to a ticket that needed a person, or an answer from the wrong article, would bring the
  customer back; counting it would flatter the system. The strict figure is the one that can be defended.
- **Consequence:** the reported first contact resolution is lower than the share answered automatically.

## D-016 Changes after the first real run (10 validation tickets)

- **What the run showed:** replies were grounded and cited, the decision log reconciled, and intent and retrieval
  were right on every ticket. One fair paraphrase was blocked by the grounding check ("missing or duplicating
  records when the collection changes" for the article's "skip or repeat records when items are inserted"),
  because the check reduced "changes" and "change" to different stems. Some calls took 4 to 7 seconds although
  Groq reported about 0.3 seconds of work: the API library was silently retrying rate-limited requests, so the
  waiting counted as processing time.
- **Changed:** words now match on their first five letters, and a number in a reply is supported when the article
  has it in digits or in words (the articles write "thirty seconds" and "two hundred"). All 24 points the model
  produced in the run now pass, and invented numbers still fail. Retries are done by our client, honouring the
  provider's retry-after hints, and every retry and second waited is counted, so latency without rate-limit waits
  (NFR-01) is measured honestly. Pacing now allows for each request's full token allowance, and the allowance
  drops from 1,000 to 700 tokens (answers used 180 to 330). Prompt PR-01 moves to 1.1: keep each point close to
  the article's wording and write numbers as the article does. A blocked draft is now kept in the decision log
  so a reviewer can judge the block (withheld if it contained private data).
- **Kept:** the 0.5 share of supported words. One label looked wrong rather than the system: VAL-0004 (rejected
  authenticator codes) is labelled for a person with no article, while every similar development ticket is
  labelled answerable from DOC-AUTH-001 and DOC-AUTH-002; the reply sent was the documented fix.

## D-017 Changes after the first full validation run (80 tickets)

- **What the run showed:** strict first contact resolution was 55.0% (44 of 80). Only 48 of the 80 tickets are
  labelled answerable, so 60.0% is the most this file allows, and 44 of those 48 were resolved. The four misses:
  VAL-0029 (a general onboarding question; retrieval returned the login and team articles, not the onboarding
  walkthrough, and the model rightly declined), VAL-0039 and VAL-0045 (blocked by the grounding check), and
  VAL-0080 (answered from DOC-DEPLOY-003, "Build failures caused by dependency resolution", which is exactly the
  ticket's problem; the label names DOC-DEPLOY-001, the health-check article, so this is a label error).
- **Answers on tickets labelled for a person (17, none on the must-never list):** reviewed one by one, every
  reply is grounded in its cited article and most answer the question directly (VAL-0060 tells the customer to
  compute the webhook signature over the raw body, the documented cause of the exact symptom described). These
  labels cannot be predicted from the text. Among tickets whose intent can be answered, a text classifier
  trained on the development labels separates "needs a person" from "answerable" barely better than chance (area
  under the curve 0.59 in grouped cross-validation on development, 0.57 on validation; 0.5 is chance).
  Near-identical texts carry both labels: VAL-0051 is labelled for a person and VAL-0062, the same log-forwarding
  message, answerable. For the nine such validation tickets whose text also appears in development, the
  development majority label agrees in two. A gate trained on these labels would have escalated 15 validation
  tickets to catch 5 of them, losing 10 answerable ones. **Not changed**; reported as label noise.
- **Fairness:** the 29.5-point gap between tiers mostly comes from the labels: 50% of standard-plan tickets are
  labelled answerable, against 70% of business tickets. Among tickets labelled answerable, the system resolved
  100% for business and enterprise and 81.0% (17 of 21) for standard. All four misses happen to be standard-plan
  tickets, and none of their causes involves the plan. Fluency: non-fluent writers had 100% of their answerable
  tickets resolved against 90% for fluent writers; the 16.9-point gap comes from the labels (42.1% against 65.6%
  answerable). The metrics report now shows, for every group, the share labelled answerable, the share of those
  resolved, and the gap on the second, which is the part the system controls.
- **Changed:**
  1. *Citation repair.* A point whose cited passage does not support it, when another retrieved passage does,
     now cites that passage. In the run, VAL-0037 cited an article's causes section for a sentence from its
     resolution section and was blocked. It now passes; it is one of the tickets labelled for a person.
  2. *One revision.* A point that is still unsupported goes back to the model once, with prompt PR-03 v1.0, to
     be restated in a passage's words or dropped. The validator then checks the new draft from scratch, so this
     can lift a block but not weaken a check. It applies to VAL-0039 (two paraphrases at 43% and 44% support)
     and VAL-0045 (an invented instruction to cancel and restart an export).
  3. *Opening and closing lines.* A line that claims an action is replaced by a plain one. VAL-0066 opened "I
     can confirm the location of the customer's data for you", while the reply rightly offers a specialist's
     written confirmation instead. The validator's commitments check now also fails claims that someone has
     confirmed, checked or escalated something, anywhere in a reply.
- **Checked before re-running:** the run was replayed offline from its model cache. All 66 first drafts came back
  identical, and the changes affect exactly four tickets: VAL-0037, VAL-0039, VAL-0045 and VAL-0066. Two of
  these need a model call for the revision.
- **Kept:** the routing rules, the thresholds (retrieval 0.25, routing confidence 0.90, word support 0.5) and
  prompts PR-01 and PR-02. Keeping the prompts unchanged means every first draft comes from the cache, so the
  second run differs from the first only by these changes. Validation figures after this change are no longer a
  clean holdout. The first run, committed as "Evaluation: first full validation run", remains the honest
  estimate; the second run measures the fixes.
- **Seen, not changed:** retrieval could favour the articles that the predicted intent usually needs, which
  would catch VAL-0029-type misses. That was not attempted before the deadline. "Compliance review" (VAL-0037)
  is not made a sensitive word, because the six development data-location tickets that mention compliance are
  all labelled answerable.
