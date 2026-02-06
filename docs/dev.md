# Development

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
pip install -e ".[dev,docs]"
```

## Lint and test

```bash
ruff check .
pytest -q
```

## Build docs locally

```bash
mkdocs serve
```
