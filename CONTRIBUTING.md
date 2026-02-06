# Contributing

Thanks for helping improve Compounding Memory.

## Development quickstart

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
pip install -e ".[dev,docs]"

ruff check .
pytest -q
mkdocs build --strict
```

## Design constraints

- Do not copy raw Codex history into durable notes.
- Prefer deterministic, stdlib-only runtime behavior.
- Keep secret lint fail-closed and avoid printing secrets.
