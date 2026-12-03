.PHONY: install test simulate check-sources run

install:
	python3 -m venv .venv
	.venv/bin/pip install -e ".[dev]"

test:
	.venv/bin/pytest -q

simulate:
	.venv/bin/lovec simulate

check-sources:
	.venv/bin/lovec check-sources

run:
	.venv/bin/lovec run
