# Install

## Install as a Codex skill (recommended)

Clone into your Codex skills directory:

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/davelindo/codex-skill-compounding-memory ~/.codex/skills/compounding-memory
```

Then run scripts via:

```bash
python ~/.codex/skills/compounding-memory/scripts/stripe.py --help
```

## Python dependencies (automatic)

`digest-history` uses CPU embeddings via `fastembed`.

On first run it will automatically create a managed venv under `CODEX_HOME/.cache/compounding-memory/.venv` and install what it needs.

If you prefer installing into your current environment (optional):

```bash
python -m pip install -e .
```

## Configure CODEX_HOME (optional)

By default, the tools use `~/.codex`.

To use a different directory:

```bash
export CODEX_HOME="$HOME/.codex"
```
