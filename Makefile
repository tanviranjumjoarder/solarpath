# Two documented commands (NFR-18): make setup && make run
PYTHON ?= python3.12
setup:
	$(PYTHON) -m venv .venv
	. .venv/bin/activate && pip install -r requirements-lock.txt -r requirements-app.txt

run:
	. .venv/bin/activate && PYTHONPATH=src python -m solarpath run

test:
	. .venv/bin/activate && python -m pytest tests -q

check:
	. .venv/bin/activate && ruff check src tests/app tests/browser && python -m pytest tests -q --timeout=300 --cov=solarpath.domain --cov-fail-under=80

# Keep demonstrations separate from the normal app's var/ directory.
demo-setup:
	. .venv/bin/activate && SOLARPATH_DATA_DIR=var/demo PYTHONPATH=src python -m solarpath demo

demo-run:
	. .venv/bin/activate && SOLARPATH_DATA_DIR=var/demo PYTHONPATH=src python -m solarpath run

# Start the demo in the background (Codespaces dev container; Linux). Log: /tmp/solarpath.log.
# Detached (setsid) so a Ctrl+C or a restarted terminal does not stop it; does nothing if it is already running.
demo-start:
	@if curl -sf http://127.0.0.1:8000/health > /dev/null 2>&1; then \
		echo "SolarPath is already running: open port 8000 in the Ports tab."; \
	else \
		setsid nohup $(MAKE) demo-run > /tmp/solarpath.log 2>&1 < /dev/null & \
		echo "SolarPath is starting on port 8000 (log: /tmp/solarpath.log). Sign in with password solarpath."; \
	fi

# Print the demo sign-ins created by demo-setup (shared demo password, synthetic data only).
demo-logins:
	@echo "SolarPath demo sign-ins (password for every demo user: solarpath):"
	@cat var/demo/demo_users.txt
	@echo "coordinator = uploads and fixes; reviewer = checks values and accepts; maintainer/admin = rule pack."

.PHONY: setup run test check demo-setup demo-run demo-start demo-logins
