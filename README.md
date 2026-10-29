# SolarPath

Evidence readiness review before the final FPL net-metering submission: a requirements baseline, UML models and a synthetic evidence pack for CEN5035 / CEN 4010 Assignment 1 (Tanvir Anjum Joarder, Florida Atlantic University, Fall 2026).

> **Status:** analysis and design baseline plus the final-project application, Increments A-D, with a server-rendered browser workspace, a JSON API and a command-line work list. See `docs/retrospective.md` for what is built and what is not. Every number in the report and in this README comes from files in this repository.

## Features

Each feature names the function that implements it, so the README, the code and the UML describe the same system.

| Feature | Where it is implemented | Requirement |
|---|---|---|
| Upload checks, SHA-256 dedupe, write-once versions | `domain/documents.upload`, `domain/pdfcheck.check` | FR-03 to FR-06 |
| Value extraction with page-cited sources (deterministic reader; GenAI optional) | `domain/reader.DeterministicReader`, `domain/worker.Worker` | FR-07 to FR-10 |
| Rule pack RP-1.0 (14 active rules) producing flags | `domain/rules.evaluate` | FR-11 to FR-13 |
| Append-only reviewer decisions; corrections need a reason and a source | `domain/review` | FR-14 |
| Tasks with owner and due date; overdue and unowned-flag escalation | `domain/review.assign_task`, `review.escalations` | FR-15, FR-16 |
| Readiness guard (refuses on blockers, stale versions, running jobs) | `domain/review.guard_reasons`, `review.accept_readiness` | FR-17 |
| Work list: open tasks soonest due first, owner and project filters, overdue and same-day warnings | `domain/review.worklist`, `python -m solarpath worklist` | FR-16, FR-24 |
| Project queue with filters, project search, the soonest task and a suggested next step | `domain/review.queue` (also `GET /queue?q=`) | FR-24 |
| Re-run extraction of the current version only; a repeated request reuses the running job | `domain/documents.request_rerun` | FR-20 |
| Browser workspace: value search and filters, upload size check, entries kept after an error, keyboard and screen-reader labels | `web/ui.py`, `web/static/app.js` (progressive enhancement; every action is still a server form) | NFR-06, UR-09 |
| Immutable internal reports; Stale on revision | `domain/reports` | FR-18, FR-19 |
| Two-person rule-pack activation | `domain/rulepacks` | FR-23 |
| Backup, restore, admin deletion | `backup.py`, `domain/deletion` | NFR-13 to NFR-15 |

## What is here

| Path | Contents |
|---|---|
| `docs/report/out/` | The Solution Design Report: `SolarPath_Solution_Design_Report.pdf` (submission, with this package embedded as an attachment) and `.html` (interactive) |
| `registers/requirements.yaml` | Single source of truth: goals, stakeholders, UR, FR (25), NFR (18), AIR (9), constraints, assumptions, questions, risks, scenarios, increments |
| `registers/rule_pack/RP-1.0.yaml` | 14 active documentary rules (2 interpretation rules limited to NeedsConfirmation) + 1 inactive (source conflict), each with source locator and verbatim quote |
| `registers/source_register.yaml` | Public sources retrieved 2026-09-25 with SHA-256 hashes |
| `models/` | 20 PlantUML sources, shared theme, `diagrams.yaml` (cards, lifeline map), `exports/` SVG + PNG |
| `data/` | Synthetic pack: `generator/` (spec + generator), `runtime_inputs/` (125 PDFs), `oracle/` (ground truth), `events/`, `schemas/`, `manifest.csv`, `dataset_card.md` |
| `src/solarpath/` | The application (see "How the code is organized") |
| `tests/` | `app/` (application), `browser/` (keyboard), `dataset/` (EV-01, EV-02) and `registers/` (EV-03 to EV-05) |
| `tools/` | Evidence scripts, `evaluate.py`, `planted_bugs.py`, `worklist_demo.py` |
| `docs/evidence/` | JUnit results, environment record, evaluation, planted-bug results, work-list sample |
| `docs/` | AI log, AI interactions, AI class-model draft, bug log, design reference, CodePath lessons applied, change log, Kanban board, decisions, retrospective, demo script, outreach kit |

## How the code is organized

| Module | What it does |
|---|---|
| `__main__.py` | Command line: `seed`, `run`, `demo`, `worklist`, `backup`, `restore`, `ai-check` |
| `config.py`, `db.py`, `security.py` | Settings from the environment, SQLAlchemy tables, signed sessions |
| `domain/` | Every decision: `documents` and `pdfcheck` (intake); `reader`, `extraction`, `worker`, `units`, `facts` (values); `rules` (RP-1.0); `review` (decisions, tasks, guard, queue, work list); `reports`, `rulepacks`, `access` (authorization), `audit`, `deletion` |
| `web/` | `app.py` (JSON API) and `ui.py` (screens). Both only call `domain/`; `tests/app/test_layers.py` checks this |
| `adapters/` | Optional GenAI clients (`claude.py`) and the fake client used in tests (`mock.py`) |
| `rulepack/`, `schemas/` | The packaged rule pack and the JSON schema for extracted values |

## Reproduce everything

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-lock.txt
./tools/fetch_sources.sh          # optional: re-download public sources for the quote/hash checks
./tools/run_evidence.sh           # regenerate the pack, models, and run all checks
python docs/report/build_report.py  # HTML + PDF (needs Google Chrome for the PDF)
```

PlantUML 1.2026.8 and a Java runtime are needed to re-render diagrams (`plantuml -tsvg -o exports models/*.puml`).

## Data policy

All project documents are synthetic and every page is stamped *SYNTHETIC EDUCATIONAL DATA - NOT VALID FOR SUBMISSION*. Public sources are cited, hashed and not redistributed (`sources_cache/` is git-ignored). The application must never read `data/oracle/` or `data/events/`.

## Run the application

```sh
make setup                              # Python 3.12 venv and pinned packages
PYTHONPATH=src .venv/bin/python -m solarpath demo   # optional: 5 synthetic demo projects
make run                                # http://127.0.0.1:8000  (bound to this machine only)
```

Demo sign-ins are created on first start; their random passwords are in `var/demo_users.txt` (git-ignored):
`coordinator1`, `coordinator2` (coordinators), `reviewer1` (reviewer), `maintainer1` (rule maintainer), `admin1` (administrator).

| Screen | Who | What it does |
|---|---|---|
| Queue (`/ui`) | coordinator, reviewer | Projects you belong to, filtered by status, flag rule, owner, due date, extraction state |
| Project page | coordinator, reviewer | Documents and upload, flags with tasks and escalation, extracted values with review decisions, readiness guard, external milestones, reports, audit |
| Source viewer | coordinator, reviewer | The page text with the cited value highlighted |
| Rule packs | maintainer, administrator | Propose a version; a different person activates it |
| Settings | administrator | Backup instructions, AI status, project deletion |

The JSON API behind the screens is under `/projects`, `/queue` and `/rulepacks` (same authorization).

### AI agents (off by default)

Three GenAI capabilities are built (`src/solarpath/adapters/claude.py`): the candidate extractor, the slot checker and the
flag-explanation drafter. They run only when both `ANTHROPIC_API_KEY` and `SOLARPATH_AI=on` are set (see `.env.example`).
Model `claude-opus-5-5` by default, no tools, one document per call, server-side refusal fallback, a USD 2.00 cost cap
per project per day, and a provenance row per call (`ai_call` table, no text). Without a key the deterministic reader,
the rule-based slot check and template explanations are used. **The agents were tested against a fake client only;
they have not been run against the real API.**

### Command-line work list (CLI first)

Domain behaviour is checked from the terminal before it is wired to a screen. `worklist` prints a user's open tasks across their projects, soonest due first, then the warnings. It never changes data.

```sh
PYTHONPATH=src .venv/bin/python -m solarpath worklist                          # coordinator1 by default
PYTHONPATH=src .venv/bin/python -m solarpath worklist --owner reviewer1        # one task owner
PYTHONPATH=src .venv/bin/python -m solarpath worklist --project DEMO-P09       # one project
```

## Sample Output

From `tools/worklist_demo.py`: the five demo projects, three tasks with fixed due dates, and the clock fixed at 29 Oct 2026 (also saved in `docs/evidence/worklist_sample.txt`):

```
$ python -m solarpath worklist
Work list for coordinator1 (3 open tasks)
  2026-10-27  DEMO-P05     #1   coordinator1  Ask the installer for the permit record  OVERDUE
  2026-11-02  DEMO-P09     #2   coordinator1  Ask which service address is correct
  2026-11-02  DEMO-P22     #3   coordinator1  Request the main panel rating
Warnings (2)
  WARNING: Overdue since 2026-10-27: DEMO-P05 task 1 (coordinator1)
  WARNING: coordinator1 has 2 tasks due 2026-11-02: DEMO-P09#2, DEMO-P22#3

$ python -m solarpath worklist --project DEMO-P09
Work list for coordinator1 (1 open tasks)
  2026-11-02  DEMO-P09     #2   coordinator1  Ask which service address is correct
Warnings (0)
```

### Other commands

```sh
make check                                                  # lint + tests + 80% domain coverage gate
PYTHONPATH=src .venv/bin/python -m solarpath backup FOLDER  # then: restore FOLDER
.venv/bin/python tools/evaluate.py                          # one-time evaluation on the locked acceptance set
.venv/bin/python tools/planted_bugs.py                      # do the tests catch planted bugs? (docs/evidence/planted_bugs.md)
PYTHONPATH=src .venv/bin/python tools/worklist_demo.py      # reproduce the sample output above
```

## Testing SolarPath

```sh
make check            # ruff, every test, 80% coverage gate on domain/
python -m pytest      # tests only (pyproject.toml sets the paths)
```

The tests cover upload safety, authorization on every route, extraction against the oracle on the 94 development and validation documents, every rule against the oracle's expected flags, the R-04 tolerance boundary, reviewer decisions, the readiness guard (including a two-reviewer race), tasks, escalation and the work list, reports and staleness, rule-pack control, backup and restore, model conformance (SM-01, SM-02, PKG-01), layer separation, accessibility structure and contrast, and the requirements, dataset and model registers.

```
$ make check
All checks passed!   (ruff)
TOTAL                                 1443     49    97%
Required test coverage of 80% reached. Total coverage: 96.60%
371 passed, 2 skipped, 1 warning in 197.24s (0:03:17)
```

Planted-bug check: 12 of 12 planted bugs caught. The first run caught 7 of 8 and exposed an untested R-04 boundary, which is now tested (BUG-20) (`docs/evidence/planted_bugs.md`).

**Confidence:** ★★★★☆ (4 / 5). Every behaviour above is tested, and the planted-bug check shows the tests fail when key lines are broken. One star is held back because all data is synthetic from one generator, the GenAI agents were tested against a fake client only, and the Docker and axe-core checks were not run.

## Demo Walkthrough

1. `make setup`, then `PYTHONPATH=src .venv/bin/python -m solarpath demo` loads five synthetic projects, and `make run` opens http://127.0.0.1:8000. Passwords are in `var/demo_users.txt`.
2. Sign in as `coordinator1`. The queue shows the five projects, with states set by the rules, and filters for status, rule, owner, due date and extraction state.
3. Open DEMO-P05. R-02 (missing permit record) blocks readiness. Assign a task with an owner and a due date. Closing the task does not close the flag; only the late permit document does.
4. Open DEMO-P09. R-11 shows both service addresses side by side and picks no winner. A reviewer decides, citing a source.
5. Sign in as `reviewer1` and open DEMO-P01. Follow a value's page link to see the highlighted source text, accept the values, then accept readiness. The guard re-checks versions at that moment. Download the internal report.
6. As `coordinator1`, upload the revised equipment sheet for DEMO-P15. Readiness becomes Stale, the old report keeps its exact bytes, and a re-review task appears.
7. In the terminal, `python -m solarpath worklist` lists open tasks soonest due first and warns about overdue tasks, one owner with several tasks due the same day, and blocking flags nobody owns yet:

```
$ python -m solarpath worklist
Work list for coordinator1 (3 open tasks)
  2026-10-27  DEMO-P05     #1   coordinator1  Ask the installer for the permit record  OVERDUE
  2026-11-02  DEMO-P09     #2   coordinator1  Ask which service address is correct
  2026-11-02  DEMO-P22     #3   coordinator1  Request the main panel rating
Warnings (2)
  WARNING: Overdue since 2026-10-27: DEMO-P05 task 1 (coordinator1)
  WARNING: coordinator1 has 2 tasks due 2026-11-02: DEMO-P09#2, DEMO-P22#3

$ python -m solarpath worklist --project DEMO-P09
Work list for coordinator1 (1 open tasks)
  2026-11-02  DEMO-P09     #2   coordinator1  Ask which service address is correct
Warnings (0)
```

The timed version for a live demo is `docs/demo_script.md`.

## Using AI on this project

AI coding assistants were used for design, code, tests and documents, under the rules in `docs/design_reference.md`. Every AI contribution and its review is in `docs/ai_log.md` and `docs/ai_interactions.md`, and every real bug is in `docs/bug_log.md`. How the CodePath AI110 lessons (Weeks 1-4) were applied: `docs/codepath_lessons_applied.md`.
