# Security posture

This project is designed to reduce accidental secret leakage into durable notes.

## What it does

- Secret-like pattern detection (`lint`) over `CODEX_HOME/memory.md` and `CODEX_HOME/memories/**/*.md`.
- Fail-closed behavior: lint returns non-zero on any match.
- Stripe input pre-check: refuses to write if any input field matches a secret-like pattern.
- Digest is aggregate-only: it does not write raw history lines to disk. It computes embeddings from a sanitized representation.
- Onboarding seed (first run) is aggregate-only: it seeds baseline curated files from history signals, not raw logs.

## What it does not do

- It cannot guarantee secret-free output.
- It does not do full DLP or sophisticated entity recognition.

## Recommendations

- Treat `CODEX_HOME/memories/_ingest/` as intermediate, not curated.
- Promote only general lessons to curated files.
- Run `lint` after any manual edits.
