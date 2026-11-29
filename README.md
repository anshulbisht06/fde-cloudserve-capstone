# CloudServe support system — FDE capstone

Capstone project for the Forward Deployed AI Engineering course: an AI-assisted customer-support system for
CloudServe Solutions, a fictional client.

**Status:** the full chain works: ingest, classification, retrieval, routing, generation, validation, the
decision log and the evaluation harness.

## What you need

- Python 3.11 (3.12 also works). Install it from [python.org](https://www.python.org/downloads/) or with
  Homebrew: `brew install python@3.11`.
- Git.
- A free Groq API key from <https://console.groq.com/keys>.
- About 1 GB of disk space, and internet access.

Supported: macOS (Intel on macOS 13 or newer, and Apple Silicon), Linux and Windows. Every package installs
from a prebuilt build; nothing is compiled and PyTorch is not needed.

## Get the code

```bash
git clone https://github.com/anshulbisht06/fde-cloudserve-capstone.git
cd fde-cloudserve-capstone
```

The repository is private, so you need access to clone it. Alternatively, unzip the submitted copy and open a
terminal in its folder. Every command below runs from the project folder.

## Setup on macOS or Linux

Run these from the project folder:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

Then open `.env` and replace `your_groq_key_here` with your Groq key.

## Setup on Windows (PowerShell)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
copy .env.example .env
```

Then open `.env` and replace `your_groq_key_here` with your Groq key.

Activate the environment (`source .venv/bin/activate`, or `.venv\Scripts\Activate.ps1` on Windows) in every
new terminal before running anything below.

## Check the model connection

```bash
python -m scripts.check_model
```

A working setup prints the provider, model and latency, then `Reply: 'ready'` (or similar).
If it prints `Setup problem`, the key is missing from `.env`. If it says the model is not available, it
lists the models your key can use; you can also list them with:

```bash
python -m scripts.list_models
```

Providers retire models: Groq shut down `llama-3.1-8b-instant` on 16 August 2026, which is why the default
is now `openai/gpt-oss-20b`.

## Check that tickets load

```bash
python -m scripts.show_ingest
```

Prints how many tickets loaded from each channel, anything that had to be repaired, and one normalised
ticket from each of the four channels. Add `--file path/to/tickets.json` to check another file.

## Build the search index

```bash
python -m scripts.build_index
```

The first run downloads the embedding model (about 80 MB, once) and builds the index of the 29 articles in
`storage/chroma`, which takes under a minute. Later runs reuse both, and the index rebuilds itself if the
articles change. The script then shows the three closest passages for a few sample questions; try your own
with `--query "your question"`.

## Run the system over a ticket file (the evaluation harness)

```bash
python -m evaluation.harness --input data/validation_tickets.json --output evaluation/results/validation
```

One command processes every ticket in the file, unattended, and writes to the output folder:

| File | What it holds |
|---|---|
| `metrics_report.md` | the metrics report: volume, business, technical, governance, fairness, seen against new |
| `metrics.json` | the same figures, exactly |
| `responses.jsonl` | one line per ticket: the reply sent, or the escalation with its hand-off summary |
| `escalation_queue.json` | escalated and blocked tickets, urgent first, then oldest |
| `decisions.db`, `decisions.jsonl` | the decision log (SQLite, and the same as JSON Lines) |

The final results, with how far to trust each figure, are in `evaluation/RESULTS.md`.

The input can be any ticket file in the same format (a JSON list, or JSON Lines). For a quick check, add
`--limit 10`. A full run of 80 to 120 tickets takes about 10 to 25 minutes, because calls to the model are paced
to stay inside Groq's free tier (7,000 tokens a minute); answers are cached in `storage/llm_cache.db`, so
repeated tickets and reruns are fast and free. Add `--no-cache` to call the model afresh.

Nothing stops a run part-way: a ticket that cannot be answered, an outage of the model provider or an error on
one ticket each end in a logged escalation. Exit code 0 means the run finished; 2 means the input could not be
read.

**The gate (failures induced on purpose):**

```bash
bash scripts/run_gate.sh
```

This runs `data/gate/never_seen_tickets.jsonl`, 22 records the system has never seen (including two malformed
records, a duplicate ID, an empty ticket, an injection attempt and a ticket in Spanish), five times: normally,
with the model provider disconnected, with a one-millisecond timeout, with the system's own rate-limit pacing
turned off so the provider's limit is reached, and with the retrieval threshold at 0.99 so nothing is found.
The settings apply to one run each and never change `.env`. It makes about 25 model requests. At the end,
`scripts/gate_summary.py` checks every run and writes `docs/build/gate_report.md`.

**Kill switch:** to stop all automatic replies at once, set `AUTO_REPLIES_OFF=1` in `.env`, or create the file
`storage/AUTO_REPLIES_OFF` (it takes effect at the next ticket, even during a run). Every ticket then goes to a
person. Delete the file, or set the value back to 0, to resume.

## Measure the classifier and tune retrieval

```bash
python -m scripts.evaluate_classifier
python -m scripts.tune_retrieval
```

The first tests the intent classifier on texts it was not trained on and writes
`docs/build/classifier_evaluation.md`. The second searches the index for every development ticket, tries
retrieval thresholds from 0.10 to 0.80 and writes `docs/build/retrieval_tuning.md`, the evidence behind the
threshold in `docs/decisions.md`. Neither calls the language model.

## Run the tests

```bash
python -m pytest
```

The tests never call the model provider or download the embedding model, so they run offline and without
an API key.

## Project layout

```
README.md            setup and run instructions
requirements.in      top-level dependencies
requirements.txt     every dependency pinned (generated from requirements.in)
.env.example         every setting, placeholder values only
src/                 application code
  config.py          settings, read from .env
  llm.py             the one place that calls the language model
  ingest.py          tickets from all four channels into one normalised form
  corpus.py          the 29 articles, split into citable passages
  index.py           the search index (embeddings stored in Chroma)
  classify.py        intent and urgency, with confidence
  retrieve.py        the articles relevant enough to answer from
  routing.py         answer automatically or send to a person, and why
  generate.py        drafts a reply from the retrieved passages
  validate.py        guardrails: checks every draft before it is sent
  pipeline.py        the LangGraph graph that runs one ticket through every step
  decision_log.py    writes every decision (SQLite and JSON Lines)
evaluation/          the evaluation harness and its results
  harness.py         the one command that runs a whole ticket file
  metrics.py         the metrics report
  results/           output folders of recorded runs
scripts/
  check_model.py     day-one check that the model provider answers
  list_models.py     lists the models your key can use
  show_ingest.py     prints one normalised ticket from each channel
  build_index.py     builds the search index and tries sample questions
  evaluate_classifier.py  tests the classifier on unseen texts
  tune_retrieval.py  chooses the retrieval threshold from the development data
  discovery_stats.py Stage 1 figures (writes docs/discovery/ticket_stats.md)
prompts/             versioned prompt library (build/ holds PR-01 and PR-02)
tests/               automated tests, run with python -m pytest
docs/                architecture notes, design decisions, AI-use log, build evidence (build/)
data/                the course datasets (see data/README.md)
storage/             created at runtime; never committed
.github/workflows/   continuous integration
```

## Configuration

All settings live in `.env` (copied from `.env.example`):

| Variable | Purpose |
|---|---|
| `LLM_PROVIDER` | `groq` (default) or `openrouter` |
| `GROQ_API_KEY`, `GROQ_BASE_URL`, `GROQ_MODEL` | Groq connection; default model `openai/gpt-oss-20b` |
| `LLM_REASONING_EFFORT` | how much a reasoning model thinks first: `low` (default), `medium` or `high` |
| `LLM_TEMPERATURE` | optional; sent only when set |
| `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL`, `OPENROUTER_MODEL` | optional fallback provider |
| `EMBEDDING_MODEL` | embedding model for retrieval (`all-MiniLM-L6-v2`) |
| `CHROMA_PATH`, `DATABASE_PATH` | where the vector store and decision log are kept |
| `RETRIEVAL_TOP_K` | how many passages retrieval returns |
| `CONFIDENCE_THRESHOLD` | routing threshold; to be set from the development data |
| `LOG_LEVEL` | logging detail |

## Data

`data/` holds the four course datasets: 500 development tickets, 80 validation tickets, 200 reference
answers and the 29 knowledge-base articles. The hidden 120-ticket assessment set is not included; the
evaluation harness will take any file with the same schema through its `--input` argument.

## AI assistance and attribution

Parts of this repository were drafted with AI assistance (Claude, by Anthropic). Each use is recorded in
`docs/ai_use_log.md`, and the project report contains the full declaration.
