# Final validation (1 December 2026)

The Executed table records saved results for the final submission on macOS (Apple silicon), Python 3.12.15, Google Chrome. The tables separate saved local results from earlier evaluations and remote CI. Each result cites its evidence.

## Executed

| Check | Command | Result | Evidence |
|---|---|---|---|
| Fresh install | `make setup` | Pinned requirements installed into a new `.venv` | — |
| Lint | `ruff check src tests/app tests/browser` | All checks passed | [final_check.log](final_check.log) |
| Full test suite with coverage gate | `pytest tests --cov=solarpath.domain --cov-fail-under=80` | **420 passed, 2 skipped, 0 failed**; domain coverage **96.84%** | [final_check.log](final_check.log), [final_junit.xml](final_junit.xml) |
| Real browser | included above (`tests/browser/test_keyboard.py`, Chrome) | Keyboard-only sign-in, project creation and upload passed | final_junit.xml |
| Demonstration, end to end | `tools/record_demo.py` | All 15 steps completed in Chrome on a fresh workspace; video, screenshots, report and trace written | [../demo/](../demo/) |
| Performance, 30 runs each | `tools/measure_performance.py` | Upload-to-candidates p95 0.089 s (target 5 s); report p95 0.005 s (target 10 s) | [performance.md](performance.md) |
| Condition B pipeline, no network | `tools/evaluate_ai.py --mock` | 34 AI-path calls on the 6 locked projects; all 32 invented values marked Unsupported; 0 of 6 wrongly ready. Tests the controls, not model accuracy | [evaluation_B_mock.md](evaluation_B_mock.md) |
| Real-format test | `sh tools/fetch_realformat.sh` then `tools/evaluate_realformat.py` | 3 public documents with real layouts: reader found 0 of 10 labelled values and invented 0; with three reviewer-entered plan-set values, R-04 reported "28 x 320 W = 8.96 kW but EQS states 7.84 kW", a mismatch the published plan set contains | [realformat.md](realformat.md) |
| Readiness trace | `python -m solarpath trace DEMO-P12` | R-04 and R-11 blocking with EQS/SLD sources, as in Assignment 2 §7.6 | [../demo/trace_DEMO-P12.md](../demo/trace_DEMO-P12.md) |

The two skipped tests compare against the retrieved public source cache, which is not redistributed
(`tools/fetch_sources.sh` rebuilds it).

## Carried forward (run earlier, not repeated)

| Check | Result | Why not repeated | Evidence |
|---|---|---|---|
| Locked acceptance evaluation, Condition A | 366/369 values (99.2%), 0 false-ready of 6, 1 missed + 1 false flag | The acceptance split is evaluated once; re-running to choose a result would defeat the lock | [evaluation.md](evaluation.md), [evaluation_notes.md](evaluation_notes.md) |
| Planted-bug check | 12 of 12 caught | Domain code it guards is unchanged; the new trace module has its own tests | [planted_bugs.md](planted_bugs.md) |
| Accessibility, axe-core 4.10.3 | 0 violations on 9 page states | Screens unchanged except a timestamp format | [final_accessibility.json](final_accessibility.json) |
| Linux CI on the submitted code | Passed on ubuntu-latest at commit `a6377d0`: 419 passed, 3 skipped (the real-format test skips without its downloaded documents), domain coverage 96.71% | Later commits change only documents | [Run 46699012662](https://github.com/tanviranjumjoarder/solarpath/actions/runs/46699012662) |

## Not run (stated limitations)

Live AI provider (Condition B: the tool is ready for Anthropic, Gemini or an OpenAI-compatible model, `tools/evaluate_ai.py --live --provider ...`, but it needs a provider key), timed manual review (Condition C), Docker build, a real-installer trial and a
production security assessment. No regulatory-compliance or real-document accuracy claim is made.

## Submission risk pass (1 December 2026)

Repeated lint and the complete local suite: 384 passed, 2 skipped, 96.71% domain coverage. The saved log and JUnit above are from this run. Demonstration, performance and mock-evaluation entries retain their earlier saved results; they were not re-run in this pass. The concise report remains 11 pages with 13 figures; all 21 report repository targets exist locally. No forbidden runtime paths were tracked; a limited scan for common Anthropic/GitHub token and private-key patterns found no matches (not a security certification).

Live AI remains off by author choice. [Risk boundaries and pilot protocol](submission_risks.md) distinguish mitigations from unperformed external validation.

## Real-format and provider pass (1 December 2026)

Lint and the complete local suite after adding the real-format test and the Gemini and OpenAI-compatible providers: 420 passed, 2 skipped, 96.84% domain coverage (final_check.log, final_junit.xml). The real-format end-to-end test runs only where `tools/fetch_realformat.sh` has downloaded the public documents, so on GitHub Actions it skips. No live model call was made.
