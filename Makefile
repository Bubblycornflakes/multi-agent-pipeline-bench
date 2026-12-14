.PHONY: setup data test lint run report check
setup:
	uv sync
data:
	uv run python scripts/build_data.py
test:
	uv run pytest -q
lint:
	uv run ruff check .
run:
	uv run python -m pipebench.runner --split test
report:
	uv run python scripts/build_report.py
check: lint test
	uv run python scripts/build_data.py --check
	uv run python scripts/build_report.py --check
	uv run python scripts/publish_check.py
