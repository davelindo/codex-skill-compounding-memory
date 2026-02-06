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

## Configure CODEX_HOME (optional)

By default, the tools use `~/.codex`.

To use a different directory:

```bash
export CODEX_HOME="$HOME/.codex"
```
