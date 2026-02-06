# Compounding Memory

Keep a low-noise, compounding memory store under `~/.codex` (or `CODEX_HOME`).

What this skill is for:
- Capture durable, cross-project lessons (not project notes).
- Keep an always-on short summary (`memory.md`) and themed files (`memories/*.md`).
- Journal stripes after non-trivial runs.
- Generate aggregate-only signals from Codex history without copying raw logs.

Key commands:
- `stripe`: append a journal stripe entry and then secret-lint the store.
- `digest-history`: create a semantic, aggregate-only digest from `history.jsonl` (and seed baseline memory on first run).
- `lint`: secret-lint and enforce size caps.
