# Final validation (30 November 2026)

Everything below was executed for the final submission on macOS (Apple silicon), Python 3.12.15, Google Chrome. Each
result links to the file the tool wrote; nothing is retyped.

## Executed

| Check | Command | Result | Evidence |
|---|---|---|---|
| Fresh install | `make setup` | Pinned requirements installed into a new `.venv` | — |
| Lint | `ruff check src tests/app tests/browser` | All checks passed | [final_check.log](final_check.log) |
| Full test suite with coverage gate | `pytest tests --cov=solarpath.domain --cov-fail-under=80` | **379 passed, 2 skipped, 0 failed**; domain coverage **96.71%** | [final_check.log](final_check.log), [final_junit.xml](final_junit.xml) |
| Real browser | included above (`tests/browser/test_keyboard.py`, Chrome) | Keyboard-only sign-in, project creation and upload passed | final_junit.xml |
| Demonstration, end to end | `tools/record_demo.py` | All 15 steps completed in Chrome on a fresh workspace; video, screenshots, report and trace written | [../demo/](../demo/) |
| Performance, 30 runs each | `tools/measure_performance.py` | Upload-to-candidates p95 0.089 s (target 5 s); report p95 0.005 s (target 10 s) | [performance.md](performance.md) |
| Readiness trace | `python -m solarpath trace DEMO-P12` | R-04 and R-11 blocking with EQS/SLD sources, as in Assignment 2 §7.6 | [../demo/trace_DEMO-P12.md](../demo/trace_DEMO-P12.md) |

The two skipped tests compare against the retrieved public source cache, which is not redistributed
(`tools/fetch_sources.sh` rebuilds it).

## Carried forward (run earlier, not repeated)

| Check | Result | Why not repeated | Evidence |
|---|---|---|---|
| Locked acceptance evaluation, Condition A | 366/369 values (99.2%), 0 false-ready of 6, 1 missed + 1 false flag | The acceptance split is evaluated once; re-running to choose a result would defeat the lock | [evaluation.md](evaluation.md), [evaluation_notes.md](evaluation_notes.md) |
| Planted-bug check | 12 of 12 caught | Domain code it guards is unchanged; the new trace module has its own tests | [planted_bugs.md](planted_bugs.md) |
| Accessibility, axe-core 4.10.3 | 0 violations on 9 page states | Screens unchanged except a timestamp format | [final_accessibility.json](final_accessibility.json) |
| First passing CI run | ruff clean, tests passed on ubuntu-latest | Re-runs automatically on the next push | change_log.md (CI-FIX) |

## Not run (stated limitations)

Live AI provider (Condition B), timed manual review (Condition C), Docker build, a real-installer trial and a
production security assessment. No regulatory-compliance or real-document accuracy claim is made.
