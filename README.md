# Compounding Memory (Codex Skill)

[![CI](https://github.com/davelindo/codex-skill-compounding-memory/actions/workflows/ci.yml/badge.svg)](https://github.com/davelindo/codex-skill-compounding-memory/actions/workflows/ci.yml)
[![Docs](https://github.com/davelindo/codex-skill-compounding-memory/actions/workflows/pages.yml/badge.svg)](https://davelindo.github.io/codex-skill-compounding-memory/)
[![License](https://img.shields.io/github/license/davelindo/codex-skill-compounding-memory)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](pyproject.toml)
![Version](https://img.shields.io/badge/version-0.2.1-blue)

Capture and compound durable, cross-project lessons from long Codex runs into a small, curated memory store.

This repo is a Codex skill + a small set of Python utilities:
- `stripe`: append a structured "journal stripe" after a non-trivial run
- `digest-history`: generate an aggregate-only digest of Codex history (semantic clustering on CPU)
- `lint`: secret-lint memory files (fail closed) + enforce size caps

## What This Project Does

Compounding Memory maintains a low-noise memory store under `CODEX_HOME` (defaults to `~/.codex`):

- `CODEX_HOME/memory.md`: always-on short summary
- `CODEX_HOME/memories/*.md`: curated themed notes
- `CODEX_HOME/memories/journal/YYYY-MM-DD.md`: append-only stripes

The goal is not "project notes". It's durable patterns: what repeatedly breaks, what consistently works, and what to do next time.

## Why This Project Is Useful

- Zero setup for users: `digest-history` self-bootstraps on first run (managed venv + model download)
- Automatic onboarding: if `CODEX_HOME` has no curated memory yet, the first `digest-history` run seeds `memory.md`, `memories/failure-modes.md`, and `memories/tooling.md`
- Generalizes across stacks: semantic clustering of "episodes" (not hardcoded themes)
- Safer by design:
  - `stripe` refuses to write secret-like inputs
  - `lint` fails closed and redacts matches in output
  - `digest-history` is aggregate-only (no raw history lines written to disk)
- Fast over time: `digest-history` tails `history.jsonl` incrementally after the first run
- Portable: respects `CODEX_HOME` and runs from a skill install or any clone

## How To Get Started

### Install As A Codex Skill (Recommended)

Clone into your Codex skills directory:

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/davelindo/codex-skill-compounding-memory ~/.codex/skills/compounding-memory
```

No additional install step is required to run the scripts.

### Quick Start

All commands respect `CODEX_HOME` (defaults to `~/.codex`).

Append a stripe (this also runs `lint` by default):

```bash
python scripts/stripe.py \
  --context "What you were doing" \
  --hard-part "What was hard / non-obvious" \
  --what-worked "What fixed it" \
  --lesson "General lesson (durable)" \
  --tags "python,git"
```

Generate a semantic digest from Codex history (aggregate-only):

```bash
python scripts/digest_history.py
```

Notes:
- On first run, `digest-history` may take a minute:
  - creates a managed venv at `CODEX_HOME/.cache/compounding-memory/.venv`
  - installs `fastembed`
  - downloads the default embedding model (`BAAI/bge-small-en-v1.5`)
- If setup/download fails (offline / locked-down environment), it automatically falls back to `--embed-backend hash`.

Secret-lint the memory store:

```bash
python scripts/lint_memories.py
```

Digest outputs are written to:
- `CODEX_HOME/memories/_ingest/history-digest-<timestamp>.md`

Cluster/state is stored in:
- `CODEX_HOME/memories/_state.json`

### Optional: Install As A Python Package

If you prefer console commands:

```bash
python -m pip install -e .

compounding-memory stripe --help
compounding-memory digest-history --help
compounding-memory lint --help
```

### Configure CODEX_HOME (Optional)

```bash
export CODEX_HOME="$HOME/.codex"
```

## Where To Get Help

- Documentation site: https://davelindo.github.io/codex-skill-compounding-memory/
- In-repo docs: [docs/](docs/)
- Skill overview / workflows: [SKILL.md](SKILL.md)
- Bug reports / feature requests: https://github.com/davelindo/codex-skill-compounding-memory/issues
- Security policy: [SECURITY.md](SECURITY.md)

## Maintainers And Contributing

- Maintainer: Dave Lindo (GitHub: https://github.com/davelindo)
- Contributions: PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup, constraints, and checks.

License: MIT (see [LICENSE](LICENSE)).
