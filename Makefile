.PHONY: test lint clean

PYTHON ?= python

test:
	$(PYTHON) -m pytest

lint:
	ruff check src tests

clean:
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info
