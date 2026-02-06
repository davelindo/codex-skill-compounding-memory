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

## Digest Codex history (aggregate-only)

```bash
python scripts/digest_history.py
```

This reads `CODEX_HOME/history.jsonl` and writes an aggregate-only report to:

- `CODEX_HOME/memories/_ingest/history-digest-<timestamp>.md`

## Secret-lint memory files

```bash
python scripts/lint_memories.py
```
