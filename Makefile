.PHONY: test lint eval

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run ruff format .

eval:
	uv run pytest tests/test_fixtures_eval.py -v
