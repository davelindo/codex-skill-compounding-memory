---
name: compounding-memory
description: Capture and compound durable, general lessons learned across long Codex runs into an always-on summary plus themed notes (with strict secret redaction). Use when you want to (1) journal a post-run "stripe" (what was hard + what worked + the lesson), (2) scan Codex history for recurring gotchas, (3) curate/promote low-noise learnings by theme/library, or (4) secret-lint memory files.
---

# Compounding Memory

## Overview (What This Enables)

Maintain a low-noise, compounding memory store under `~/.codex/` (or `$CODEX_HOME`) that reinforces learnings over time:
- Always-on summary: `~/.codex/memory.md`
- Themed notes: `~/.codex/memories/*.md`
- Journal stripes: `~/.codex/memories/journal/YYYY-MM-DD.md`

## Quick Start

Run the scripts directly (works from a skill install under `~/.codex/skills/compounding-memory`, or from a git clone):

Note: `digest_history.py` self-bootstraps a managed venv under `CODEX_HOME/.cache/compounding-memory/.venv` on first run (may take a minute).

```bash
python scripts/stripe.py \\
  --context "…" \\
  --hard-part "…" \\
  --what-worked "…" \\
  --lesson "…" \\
  --tags "python,rag"

python scripts/digest_history.py

python scripts/lint_memories.py
```

## Workflows

### 1) Stripe A Lesson (Journal-First)

Do this after any non-trivial run where something was non-obvious (gotcha, repeated failure mode, tricky fix).

1. Run `scripts/stripe.py` and fill in: Context, Hard part, What worked, Lesson, Tags.
2. Immediately run `scripts/lint_memories.py` (fail closed if any secret-like content is present).

### 2) Scan Codex History (Semantic Digest; Aggregate-Only)

Use this to find recurring patterns (errors, tools, libraries) without copying raw logs.

Notes:
- The digest clusters episodes using CPU embeddings.
- First run will download an embedding model.
- If the memory store is empty, the first run seeds `memory.md` plus a couple of curated theme files.

1. Run `scripts/digest_history.py` to create a compact, redacted digest under `~/.codex/memories/_ingest/`.
2. Use the digest to decide what to promote into curated theme files.

### 3) Promote / Curate (General-Only)

Curate only lessons that are stable, general, and action-shaping:
- Keep `~/.codex/memory.md` short (always-on).
- Push details into themed files under `~/.codex/memories/`.
- Never store project-specific notes here.

### 4) Secret Lint (Non-Negotiable)

Run `scripts/lint_memories.py` after any change to `memory.md` or `memories/**`.

If it fails:
- Remove/redact the offending content.
- Re-run lint until it passes.
