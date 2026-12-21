# Common tasks. Everything runs through uv; nothing here needs a network
# connection once dependencies are installed.

.PHONY: try sync lint format typecheck test plugin check clean demo

# Run the whole desk on synthetic data in a temporary folder: offline, under a minute.
try:
	uv run shadowdesk try

sync:
	uv sync --locked

lint:
	uv run ruff check src tests scripts demo
	uv run ruff format --check src tests scripts demo

format:
	uv run ruff check --fix src tests scripts demo
	uv run ruff format src tests scripts demo

typecheck:
	uv run mypy

test:
	uv run python -I -m pytest tests -q

plugin:
	uv run python -I scripts/check_plugin.py

check: lint typecheck test plugin try

# Re-record demo/shadowdesk-demo.svg in a fresh HOME (needs network, cargo and Go).
demo:
	bash demo/record.sh

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .shadowdesk-try
