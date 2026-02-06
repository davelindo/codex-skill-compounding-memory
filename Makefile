.PHONY: lint test docs build

lint:
	ruff check .

test:
	pytest -q

docs:
	mkdocs build --strict

build:
	python -m build
