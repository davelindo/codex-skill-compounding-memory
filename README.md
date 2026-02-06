# Compounding Memory (Codex Skill)

Capture and compound durable lessons learned across long Codex runs into an always-on summary plus themed notes (with strict secret redaction).

This repo provides:
- `stripe`: journal a post-run stripe (context, hard part, what worked, lesson, tags)
- `digest-history`: cluster Codex history episodes using CPU embeddings (aggregate-only; no raw log copying)
- `lint`: secret-lint memory files and enforce size caps

## Install

### Option A: Install as a Codex skill (recommended)

Clone into your Codex skills directory:

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/davelindo/codex-skill-compounding-memory ~/.codex/skills/compounding-memory

# Install Python dependencies (required for digest-history)
python -m pip install -e ~/.codex/skills/compounding-memory
```

### Option B: Use from any clone

You can run the scripts from any directory, as long as they can write into `~/.codex` (or `CODEX_HOME`).

## Usage

All commands respect `CODEX_HOME` (defaults to `~/.codex`).

```bash
# Append a journal stripe (auto-runs secret lint)
python scripts/stripe.py \
  --context "…" \
  --hard-part "…" \
  --what-worked "…" \
  --lesson "…" \
  --tags "python,rag"

# Create a semantic-cluster digest from history.jsonl
python scripts/digest_history.py

# Secret-lint memory files
python scripts/lint_memories.py
```

If you install the package (e.g. `pip install -e .`), you can also use the console commands:

```bash
compounding-memory stripe --help
compounding-memory digest-history
compounding-memory lint
```

## Safety Model (Why This Is Safe-ish)

- `digest-history` is aggregate-only: it does not write raw history lines to disk (embeddings are computed from a sanitized representation).
- `stripe` refuses to write if inputs look like secrets.
- `lint` fails closed on secret-like patterns and enforces size caps for curated files.

## Docs

If you enable GitHub Pages for this repo, the MkDocs site is configured via `mkdocs.yml` and `docs/`.

## Development

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
pip install -e ".[dev]"

ruff check .
pytest -q
```
