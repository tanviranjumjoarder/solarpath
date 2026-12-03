# Final validation (1 December 2026; tests and CI re-run 3 December 2026)

The Executed table records saved results for the final submission on macOS (Apple silicon), Python 3.12.15, Google Chrome. The tables separate saved local results from earlier evaluations and remote CI. Each result cites its evidence.

## Executed

| Check | Command | Result | Evidence |
|---|---|---|---|
| Fresh install | `make setup` | Pinned requirements installed into a new `.venv` | — |
| Lint | `ruff check src tests/app tests/browser` | All checks passed | [final_check.log](final_check.log) |
| Full test suite with coverage gate | `pytest tests --cov=solarpath.domain --cov-fail-under=80` | **425 passed, 2 skipped, 0 failed** (3 December 2026); domain coverage **96.84%** | [final_check.log](final_check.log), [final_junit.xml](final_junit.xml) |
| Real browser | included above (`tests/browser/test_keyboard.py`, Chrome) | Keyboard-only sign-in, project creation and upload passed | final_junit.xml |
| Demonstration, end to end | `tools/record_demo.py` | All 15 steps completed in Chrome on a fresh workspace; video, screenshots, report and trace written | [../demo/](../demo/) |
| Performance, 30 runs each | `tools/measure_performance.py` | Upload-to-candidates p95 0.089 s (target 5 s); report p95 0.005 s (target 10 s) | [performance.md](performance.md) |
| Condition B pipeline, no network | `tools/evaluate_ai.py --mock` | 34 AI-path calls on the 6 locked projects; all 32 invented values marked Unsupported; 0 of 6 wrongly ready. Tests the controls, not model accuracy | [evaluation_B_mock.md](evaluation_B_mock.md) |
| Condition B, live Gemini (run once, 1 Dec 2026) | `tools/run_live_gemini.py` (`gemini-3.5-flash-lite`, free tier, budget USD 2 + 1) | 284 of 369 exact (rule-based 366); 0 values off their cited page; 0 of 6 wrongly ready; 34 calls, 2 HTTP errors recovered on retry; p95 6.5 s with paced calls. Real-format: plan set 7 of 8, scanned diagram 0 of 2 with 3 values marked Unsupported | [evaluation_B.md](evaluation_B.md), [realformat_live.md](realformat_live.md) |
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
| Linux CI on the submitted code | Passed on ubuntu-latest at commit `d9dee2d`, 3 December 2026 (change register and Docker job): 424 passed, 3 skipped (the real-format test skips without its downloaded documents), domain coverage 96.71% | Run on the submitted code; later commits change only documents | [Run 47174852778](https://github.com/tanviranjumjoarder/solarpath/actions/runs/47174852778) |
| Docker (NFR-18) | CI job `docker` in the same run: image built, demo loaded inside the container, `/health` returned `{"status":"ok"}`, the sign-in page served, and the DEMO-P12 trace showed R-04 Blocking | Windows path documented, not run | [Run 47174852778](https://github.com/tanviranjumjoarder/solarpath/actions/runs/47174852778) |
| Change control (NFR-14, AIR-07) | `tests/app/test_change_control.py` with `registers/ai_change_register.yaml`: every prompt, the extraction schema, both price tables and RP-1.0 are hashed; an unlogged change fails CI (shown failing on a test edit of the extraction prompt) | Re-running validation after a change is still started by a person | [ai_change_register.yaml](../../registers/ai_change_register.yaml) |

## Not run (stated limitations)

Live AI beyond the single Gemini run (Anthropic and OpenAI-compatible models were not run live), timed manual review (Condition C), Windows, a real-installer trial and a
production security assessment. No regulatory-compliance or real-document accuracy claim is made.

## Submission risk pass (1 December 2026)

Repeated lint and the complete local suite: 384 passed, 2 skipped, 96.71% domain coverage. The saved log and JUnit above are from this run. Demonstration, performance and mock-evaluation entries retain their earlier saved results; they were not re-run in this pass. The concise report remains 11 pages with 13 figures; all 21 report repository targets exist locally. No forbidden runtime paths were tracked; a limited scan for common Anthropic/GitHub token and private-key patterns found no matches (not a security certification).

Runtime AI is off by default; the live Gemini evaluation is recorded below. [Risk boundaries and pilot protocol](submission_risks.md) distinguish mitigations from unperformed external validation.

## Real-format and provider pass (1 December 2026)

Lint and the complete local suite after adding the real-format test and the Gemini and OpenAI-compatible providers: 420 passed, 2 skipped, 96.84% domain coverage (final_check.log, final_junit.xml). The real-format end-to-end test runs only where `tools/fetch_realformat.sh` has downloaded the public documents, so on GitHub Actions it skips. No live model call was made.

## Live Gemini pass (1 December 2026)

One live run with Google's `gemini-3.5-flash-lite` on a free-tier key (`tools/run_live_gemini.py`), prompts, rules and the locked projects unchanged. A first attempt the same day made no successful call (64 HTTP errors, 0 tokens) because the hidden-input shell script received an unusable key; it was discarded as an infrastructure failure, the script was replaced by one that checks the key with a free request before any evaluation call, and calls were spaced 5 s apart. Results: [evaluation_B.md](evaluation_B.md) and [realformat_live.md](realformat_live.md). The adapter gained only the optional spacing (`SOLARPATH_AI_MIN_INTERVAL_S`, default 0) with a test.
Lint and the complete local suite after this change: 421 passed, 2 skipped, 96.84% domain coverage (final_check.log, final_junit.xml).

## Short report and explainer pass (1 December 2026)

The report was rewritten to 6 pages with a one-picture summary as Figure 1; the explainer video (1 min 51 s) and the README animation are generated from the same drawing by `tools/build_figures.py` and `tools/build_explainer_video.py`. No application code changed, so the cited CI run and the saved test results still apply. Supporting Details (18 pages) is unchanged in content.

## Change control and Docker pass (1 December 2026)

Added the change register test and a Docker job to CI. Local suite: 424 passed, 2 skipped, 96.84% domain coverage (final_check.log, final_junit.xml). CI run 46804421371 passed both jobs. NFR-14 and NFR-18 move from partial to met; 15 of 18 quality requirements are now met within the tested scope.

## Online demo and demo sign-in pass (3 December 2026)

Added the GitHub Codespaces dev container and the shared demo password `solarpath` (set only by `make demo-setup`;
a normal start keeps random passwords). One new test checks both cases. Local suite: 425 passed, 2 skipped, 0 failed,
96.84% domain coverage (final_check.log, final_junit.xml). CI [run 47174852778](https://github.com/tanviranjumjoarder/solarpath/actions/runs/47174852778)
at `d9dee2d`: test job 424 passed, 3 skipped, 96.71%; Docker job built the image, `/health` returned ok and the
DEMO-P12 trace showed R-04 Blocking. The Codespaces start itself was checked on a fresh local clone, not inside a codespace.


## Online demo in a real codespace (3 December 2026)

Created a fresh GitHub Codespace (2-core, US East) from `main` at `491c391`. Setup finished in about 2.5 minutes. VS Code
asked twice whether to trust the folder; both times I chose **Cancel** (Restricted Mode), the most cautious answer a
grader could give. The attach step still printed "SolarPath is starting on port 8000 … Sign in with password solarpath",
and the forwarded port served the SolarPath sign-in page. `coordinator1` / `solarpath` opened the queue with all six demo
projects (P05 R-02; P09 R-11; P12 R-04 and R-11), and DEMO-P01 had no Accept control for the coordinator. `reviewer1` /
`solarpath` did get the Accept control on DEMO-P01. Earlier attempts that failed and were fixed: FINAL-41 in the change
log. The test codespaces were deleted afterwards.
