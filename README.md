# SolarPath

[![CI](https://github.com/tanviranjumjoarder/solarpath/actions/workflows/ci.yml/badge.svg)](https://github.com/tanviranjumjoarder/solarpath/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

![SolarPath in one picture: five papers must agree; SolarPath reads each value with its page, checks 14 written rules, lets AI only suggest, and a person decides](docs/figures/solarpath_explainer.svg)

**SolarPath checks a solar installer's papers before they go to FPL.** In Florida, a rooftop system goes live only after
the city inspects it and FPL approves the interconnection. Before that final submission someone has to make sure five
documents are all there and agree with each other: the module count, the kW, the permit and inspection results, the
address. A missing permit or a sum that does not add up can send the application back. SolarPath reads every value with
the page it came from, runs 14 written rules, gives each problem an owner and a due date, and lets only a person accept
the package. It never submits, signs or approves anything.

Final Project for CEN 4010 Principles of Software Engineering (Fall 2026, Dr Fernando Koch) by Tanvir Anjum Joarder.

| Start here | |
|---|---|
| Final Solution Design Report | [docs/report/out/SolarPath_Final_Solution_Design_Report.pdf](docs/report/out/SolarPath_Final_Solution_Design_Report.pdf) |
| Supporting details (worksheets, full tables) | [docs/report/out/SolarPath_Supporting_Details.pdf](docs/report/out/SolarPath_Supporting_Details.pdf) |
| Submission checklist (brief and grading criteria → evidence) | [docs/FINAL_SUBMISSION.md](docs/FINAL_SUBMISSION.md) |
| Explainer video (1 min 51 s) | [docs/demo/SolarPath_demo.mp4](docs/demo/SolarPath_demo.mp4) · [full walkthrough with a live Gemini chapter (8 min 46 s)](docs/demo/SolarPath_full_walkthrough.mp4) |
| Final presentation | [docs/presentation/SolarPath_Final_Presentation.pptx](docs/presentation/SolarPath_Final_Presentation.pptx) ([PDF](docs/presentation/SolarPath_Final_Presentation.pdf)) |
| Validation evidence | [docs/evidence/final_validation.md](docs/evidence/final_validation.md) |
| Requirement → code → test map | [docs/traceability.csv](docs/traceability.csv) |
| How the AI parts behave and fail | [docs/model_card.md](docs/model_card.md) |
| Live AI evaluation (Gemini, run once) | [docs/evidence/evaluation_B.md](docs/evidence/evaluation_B.md), [real-format documents](docs/evidence/realformat_live.md) |
| Everything else in docs/ | [docs/README.md](docs/README.md) |


## The problem

In Florida a rooftop solar system may run in parallel with the grid only after the city inspects it and FPL approves
the interconnection (Rule 25-6.065, F.A.C.). Before the final submission, the installer's coordinator compares account
numbers, addresses, permit fields and equipment values across five or more documents by hand. Anything missed comes back
as an FPL "return for deficiencies" and another correction cycle while the customer waits. FPL's count of customer solar
interconnections rose by 11,367 during 2025 (Florida PSC year-end net-metering reports), a net increase of about 45 per
working day. In a September 2026 interview, a reviewer and trainer at the Bangladesh Rural Electrification Board
described the same problems: missing papers, ratings that do not match, and versions tracked by hand. No Florida
coordinator has been interviewed yet, so the Florida workflow is still an assumption.

## What the prototype does

1. **Collect.** Create a project with its context and members; upload PDFs. Each file is validated (PDF signature,
   no encryption, at most 10 MiB and 20 pages, no JavaScript or launch actions), hashed and stored as an immutable version.
2. **Extract.** A deterministic reader proposes candidate values with page and character span. A value that is not
   literally on its cited page becomes *Unsupported*; unreadable scans and ambiguous dates stay explicit.
3. **Check.** Rule pack RP-1.0 (14 rules with public sources) finds missing evidence, wrong DC arithmetic and values that
   disagree between documents. A conflict links every source and never picks a winner.
4. **Resolve.** The coordinator gives each blocking flag an owner and a due date. Closing a task never closes a flag;
   only evidence can.
5. **Accept.** The reviewer accepts, corrects or rejects each required value with a reason, then accepts internal
   readiness. The guard re-checks versions, rule pack, reviews and flags inside one database transaction.
6. **Preserve.** An immutable, hashed internal report is exported. Any later change marks readiness *Stale*, opens a
   re-review task and leaves the old report byte-identical.

Optional AI agents (extraction, slot check, flag explanation) are **off by default** and only ever propose candidates.
Their controls are tested with a fake provider and a no-network evaluation run (`tools/evaluate_ai.py --mock`: 32 of 32
invented values marked Unsupported, 0 projects wrongly ready). One live run with Google's `gemini-3.5-flash-lite`
(1 Dec 2026, free tier, prompts and rules unchanged) matched 284 of 369 values exactly against 366 for the rule-based
reader, cited no value off its page and marked no project wrongly ready; on a public plan set it read 7 of 8 labelled
values where the rule-based reader read none.

## Architecture

One Python application (FastAPI, SQLAlchemy, SQLite) built on two of the course's canonical architectures: Document
Intelligence and Case and Workflow Intelligence. Every decision lives in `src/solarpath/domain/`. The web layer only
renders pages and routes requests, and a test fails if that changes.

![SolarPath layered architecture: presentation, application and information layers](docs/presentation/img/architecture.png)

The six steps a package goes through:

![Six steps from upload to internal report](docs/presentation/img/workflow.png)

Design records: [architecture decisions](docs/decisions.md) (ADR-01 to ADR-09), the 20 [UML models](models/) with
rendered [exports](models/exports/), and the [requirements register](registers/requirements.yaml).

## Setup and run

Prerequisites: **Python 3.12**, `make`, and internet access for the first dependency install. Google Chrome is needed
only for the browser test and the demo recorder. No paid API, Docker or database server is required.

```bash
git clone https://github.com/tanviranjumjoarder/solarpath.git
cd solarpath
make setup        # creates .venv and installs pinned dependencies
make demo-setup   # loads six synthetic demo projects into var/demo/
make demo-run     # serves http://127.0.0.1:8000/ui
```

Sign in with an account from `var/demo/demo_users.txt` (generated locally with random passwords; never commit it):
`coordinator1`, `coordinator2`, `reviewer1`, `maintainer1`, `admin1`. If port 8000 is busy, run
`SOLARPATH_PORT=8010 make demo-run`. If your Python 3.12 has another name, use `make setup PYTHON=/path/to/python3.12`.

`make demo-setup` is repeatable and keeps your review progress. `make run` uses the separate normal workspace in `var/`.

<details><summary>Without make (including Windows)</summary>

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt -r requirements-app.txt
PYTHONPATH=src SOLARPATH_DATA_DIR=var/demo .venv/bin/python -m solarpath demo
PYTHONPATH=src SOLARPATH_DATA_DIR=var/demo .venv/bin/python -m solarpath run
```

On Windows use `py -3.12 -m venv .venv`, `.venv\Scripts\python.exe`, and set `$env:PYTHONPATH="src"` and
`$env:SOLARPATH_DATA_DIR="var/demo"` in PowerShell. The Windows path is documented but was not executed.
</details>

### Configuration

| Variable | Purpose | Default |
|---|---|---|
| `SOLARPATH_DATA_DIR` | Database, stored PDFs, reports, generated credentials | `var` |
| `SOLARPATH_PORT` | Port for `run` (or `--port`) | `8000` |
| `SOLARPATH_SECRET_KEY` | Session-signing secret | generated and saved privately |
| `SOLARPATH_AI` | Set to `on` to allow the optional AI agents | `off` |
| `SOLARPATH_AI_PROVIDER` | `anthropic`, `gemini`, or `openai` (any OpenAI-compatible endpoint, including a local server) | `anthropic` |
| `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` / `OPENAI_API_KEY` | Credential for the selected provider only; the others are ignored | unset |
| `SOLARPATH_AI_MODEL` | Model name | `claude-opus-5-5` (anthropic), `gemini-3.5-flash-lite` (gemini), none (openai: required) |
| `SOLARPATH_AI_BASE_URL` | `openai` only: endpoint, HTTPS or a local `http://127.0.0.1:...` server | `https://api.openai.com/v1` |
| `SOLARPATH_AI_PRICE_IN_PER_M`, `SOLARPATH_AI_PRICE_OUT_PER_M` | `openai` only: USD per million tokens, stated by you (0 for a local model); without them no call is made | unset |
| `SOLARPATH_AI_MIN_INTERVAL_S` | `gemini` only: seconds between calls, to stay under a free-tier per-minute limit (0 to 60) | `0` |

Environment variables are read directly; `.env.example` is a reference. AI runs only when `SOLARPATH_AI=on` **and** the
selected provider's key is set. Every provider uses the same prompts, schema check, literal-support check and human
review, and SolarPath never switches provider or model after a failure. Verify the model name and current price before
enabling live AI.

## Demonstration path

Follow [docs/demo_script.md](docs/demo_script.md), or watch the [full walkthrough](docs/demo/SolarPath_full_walkthrough.mp4). Each demo
project shows one path:

| Project | Path | What to look for |
|---|---|---|
| DEMO-P01 | Normal | Source page links, reviewer decisions, guarded acceptance, exported report |
| DEMO-P05 | Missing evidence | R-02 blocks; a closed task does not close the flag; the late permit record does |
| DEMO-P09 | Conflict | Two service addresses, both sources kept, no winner |
| DEMO-P12 | Conflict + arithmetic | 22 × 400 W = 8.8 kW vs 8.00 kW stated; 20 vs 22 modules (the Assignment 2 walkthrough) |
| DEMO-P15 | Change after acceptance | EQS v2 makes readiness Stale; the old report keeps its bytes |
| DEMO-P22 | Interpretation | Missing service rating raises NeedsConfirmation, which the reviewer must acknowledge |

The terminal shows the same reasoning without a browser:

```text
$ PYTHONPATH=src SOLARPATH_DATA_DIR=var/demo .venv/bin/python -m solarpath trace DEMO-P12
| R-04 | DC arithmetic and units   | Blocking | dc_kw_stated: R-04: 22 x 400 W = 8.8 kW but SLD states 8.00 kW. ... (SLD p.1: 8.00 kW DC) |
| R-11 | Cross-document consistency | Blocking | module_count: R-11: module_count differs between EQS, SLD. Both values are kept; ... (EQS p.1: 20; SLD p.1: 22) |
## Readiness guard
- unreviewed_observations: 36
- open_flag: R-04 dc_kw_stated (Blocking)
- open_flag: R-11 module_count (Blocking)
```

Full output: [docs/demo/trace_DEMO-P12.md](docs/demo/trace_DEMO-P12.md). `python -m solarpath worklist` prints a user's
open tasks soonest-due first, with overdue and same-day warnings.

To re-record the walkthrough (screenshots, video, sample report and trace), run
`PYTHONPATH=src .venv/bin/python tools/record_demo.py`.

The submission report is 6 pages and opens with the one-picture summary. [Supporting details](docs/report/out/SolarPath_Supporting_Details.pdf) keep the discovery record, the UML views, architecture/process worksheets, the API table and the full requirement-to-test appendix.

## Test and evaluate

```bash
make check    # ruff + every test + 80% domain-coverage gate
PYTHONPATH=src .venv/bin/python tools/measure_performance.py   # NFR-07 / NFR-08 timings
PYTHONPATH=src .venv/bin/python tools/evaluate_ai.py --mock    # AI path, no network (condition B controls)
.venv/bin/python tools/run_live_gemini.py   # live Gemini run: asks for the key (hidden), checks it, runs both evaluations once
sh tools/fetch_realformat.sh && PYTHONPATH=src .venv/bin/python tools/evaluate_realformat.py   # public real-format documents
```

| Evidence | Result | Source |
|---|---|---|
| Saved local test suite (macOS) | 421 passed, 2 skipped (source cache not redistributed), 0 failed | [final_check.log](docs/evidence/final_check.log), [final_junit.xml](docs/evidence/final_junit.xml) |
| Domain coverage | 96.84% (gate 80%) | final_check.log |
| Locked acceptance evaluation, 6 synthetic projects | 366/369 values (99.2% field agreement), 0 false-ready, 1 missed + 1 false flag (explained in the report) | [evaluation.md](docs/evidence/evaluation.md) |
| Planted-bug check | 12 of 12 deliberate faults caught | [planted_bugs.md](docs/evidence/planted_bugs.md) |
| AI path with invented values (no network) | 32 of 32 marked Unsupported, 0 of 6 projects wrongly ready | [evaluation_B_mock.md](docs/evidence/evaluation_B_mock.md) |
| Live AI, Gemini `gemini-3.5-flash-lite`, run once | 284/369 exact (63 misses dropped a qualifier, 20 left a number empty, 2 kept the printed 9.88 kW); 0 values off their page; 0 of 6 wrongly ready; p95 6.5 s with paced free-tier calls; real plan set 7 of 8 | [evaluation_B.md](docs/evidence/evaluation_B.md), [realformat_live.md](docs/evidence/realformat_live.md) |
| Accessibility (axe-core 4.10.3) | 0 violations on 9 page states | [final_accessibility.json](docs/evidence/final_accessibility.json) |
| Performance, 30 runs each | upload-to-candidates p95 0.089 s (target 5 s); report p95 0.005 s (target 10 s) | [performance.md](docs/evidence/performance.md) |

Linux CI passed on the last code change: [run 46727804900](https://github.com/tanviranjumjoarder/solarpath/actions/runs/46727804900) at commit `79f2f38` (420 passed, 3 skipped, domain coverage 96.71%). The extra skip is the real-format test, whose public documents are not redistributed; later commits change only documents and the demo recorder.

The acceptance split is locked: do not tune the rules on those six projects or re-run the evaluation to pick a better
result.

## Data, safety and limitations

- All 125 project PDFs are **synthetic**, generated from seed 20260924 (`data/generator/`). The application never reads
  the oracle or event fixtures; only tests and evaluation tools do.
- Public sources are cited in `registers/source_register.yaml`; the retrieved source cache is not redistributed.
- Internal readiness is **not** utility approval, permission to operate or regulatory compliance.
- Not validated: AI beyond one Gemini run (Anthropic and OpenAI-compatible paths are contract-tested only), real installer documents, measured time savings, production hosting, Docker execution.
  The reader is tuned to the synthetic layouts. See [SECURITY.md](SECURITY.md) before any external deployment.

## Repository map

| Path | Contents |
|---|---|
| `src/solarpath/domain/` | Rules, review, readiness guard, reports, worker, trace: every decision |
| `src/solarpath/web/` | HTML screens and JSON API (render and route only) |
| `src/solarpath/adapters/` | Optional AI provider adapters (off by default) |
| `tests/` | Application, browser, dataset and register tests |
| `registers/` | Requirements, rule pack RP-1.0, source register |
| `models/` | 20 PlantUML models and rendered exports |
| `data/` | Synthetic PDF pack, generator, schemas, evaluation fixtures |
| `docs/` | Reports, presentation, demo, evidence, process records ([index](docs/README.md)) |
| `tools/` | Evaluation, demo recording, performance, accessibility, report and packaging scripts |

## Contributing, conduct and license

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SECURITY.md](SECURITY.md) and the
[changelog](CHANGELOG.md). Released under the [MIT license](LICENSE); third-party dependencies keep their own licenses
([reuse record](docs/reuse_table.md)).

Repository: https://github.com/tanviranjumjoarder/solarpath
