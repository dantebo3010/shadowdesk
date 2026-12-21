# Common tasks. Everything runs through uv; nothing here needs a network
# connection once dependencies are installed.

.PHONY: try sync lint format typecheck test plugin check clean

# Run the whole desk on synthetic data in a temporary folder: offline, under a minute.
try:
	uv run shadowdesk try

sync:
	uv sync --locked

lint:
	uv run ruff check src tests scripts
	uv run ruff format --check src tests scripts

format:
	uv run ruff check --fix src tests scripts
	uv run ruff format src tests scripts

typecheck:
	uv run mypy

test:
	uv run python -I -m pytest tests -q

plugin:
	uv run python -I scripts/check_plugin.py

check: lint typecheck test plugin try

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .shadowdesk-try
