# Usage

All commands respect `CODEX_HOME` (defaults to `~/.codex`).

## Stripe (journal-first)

```bash
python scripts/stripe.py \
  --context "What you were doing" \
  --hard-part "What was hard / non-obvious" \
  --what-worked "What fixed it" \
  --lesson "General lesson" \
  --tags "python,rag"
```

Notes:
- `stripe` refuses to write if inputs look like secrets.
- `stripe` runs `lint` after writing by default.

## Digest Codex history (semantic clusters, aggregate-only)

```bash
python scripts/digest_history.py
```

Notes:
- The digest clusters work episodes using CPU embeddings (via `fastembed`).
- First run may create a managed venv under `CODEX_HOME/.cache/compounding-memory/.venv`.
- First run will download an embedding model.
- Output is aggregate-only (no raw history lines are written).
- If your memory store is empty, the first run seeds `memory.md`, `memories/failure-modes.md`, and `memories/tooling.md`.

This reads `CODEX_HOME/history.jsonl` and writes a report to:

- `CODEX_HOME/memories/_ingest/history-digest-<timestamp>.md`

Common options:

```bash
# Adjust clustering sensitivity
python scripts/digest_history.py --cluster-threshold 0.82

# Use a different embedding model
python scripts/digest_history.py --embed-model "BAAI/bge-small-en-v1.5"

# Rebuild clusters from scratch
python scripts/digest_history.py --rebuild
```

## Secret-lint memory files

```bash
python scripts/lint_memories.py
```
