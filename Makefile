# Two documented commands (NFR-18): make setup && make run
setup:
	python3.12 -m venv .venv
	. .venv/bin/activate && pip install -r requirements-lock.txt -r requirements-app.txt

run:
	. .venv/bin/activate && PYTHONPATH=src python -m solarpath run

test:
	. .venv/bin/activate && python -m pytest tests -q

check:
	. .venv/bin/activate && ruff check src tests/app tests/browser && python -m pytest tests -q --cov=solarpath.domain --cov-fail-under=80

.PHONY: setup run test check
