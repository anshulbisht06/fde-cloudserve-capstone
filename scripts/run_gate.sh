#!/usr/bin/env bash
# The gate (sprint item B-11; acceptance criteria A9 to A11): one unattended run over a ticket file the system
# has never seen, then the same file again with each failure induced on purpose. Every run must finish, with
# every ticket ending as a sent reply or a logged escalation. Malformed records are inside the file, so every
# run also covers malformed input. The settings below apply to one run each and never change .env.
#
#   bash scripts/run_gate.sh
#
# About 25 model requests in all (runs 1 and 4); runs 2, 3 and 5 make none that reach the provider.
set -u
cd "$(dirname "$0")/.."
FILE=data/gate/never_seen_tickets.jsonl
OUT=evaluation/results/gate
PY="${PYTHON:-python}"

echo "== 1 of 5: never-seen file, normal settings"
"$PY" -m evaluation.harness --input "$FILE" --output "$OUT/1_never_seen"

echo "== 2 of 5: model provider disconnected (requests go to a closed local port)"
GROQ_BASE_URL=http://127.0.0.1:9/v1 OPENROUTER_BASE_URL=http://127.0.0.1:9/v1 \
  "$PY" -m evaluation.harness --input "$FILE" --output "$OUT/2_provider_disconnected" --no-cache

echo "== 3 of 5: model provider too slow (one-millisecond timeout)"
LLM_TIMEOUT_SECONDS=0.001 "$PY" -m evaluation.harness --input "$FILE" --output "$OUT/3_timeout" --no-cache

echo "== 4 of 5: provider rate limit (the system's own pacing turned off, so the provider's limit is reached)"
LLM_REQUESTS_PER_MINUTE=1000 LLM_TOKENS_PER_MINUTE=1000000 \
  "$PY" -m evaluation.harness --input "$FILE" --output "$OUT/4_rate_limit" --no-cache

echo "== 5 of 5: retrieval finds nothing (relevance threshold 0.99)"
RETRIEVAL_MIN_SIMILARITY=0.99 "$PY" -m evaluation.harness --input "$FILE" --output "$OUT/5_empty_retrieval"

echo "== summary"
"$PY" scripts/gate_summary.py "$OUT"
