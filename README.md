# SolarPath

Evidence readiness review before the final FPL net-metering submission: a requirements baseline, UML models and a synthetic evidence pack for CEN5035 / CEN 4010 Assignment 1 (Tanvir Anjum Joarder, Florida Atlantic University, Fall 2026).

> **Status:** analysis and design baseline plus the final-project application, Increments A-D (JSON API, no HTML screens yet). See `docs/retrospective.md` for what is built and what is not. Every number in the report comes from files in this repository.

## What is here

| Path | Contents |
|---|---|
| `docs/report/out/` | The Solution Design Report: `SolarPath_Solution_Design_Report.pdf` (submission, with this package embedded as an attachment) and `.html` (interactive) |
| `registers/requirements.yaml` | Single source of truth: goals, stakeholders, UR, FR (25), NFR (18), AIR (9), constraints, assumptions, questions, risks, scenarios, increments |
| `registers/rule_pack/RP-1.0.yaml` | 14 active documentary rules (2 interpretation rules limited to NeedsConfirmation) + 1 inactive (source conflict), each with source locator and verbatim quote |
| `registers/source_register.yaml` | Public sources retrieved 2026-09-25 with SHA-256 hashes |
| `models/` | 20 PlantUML sources, shared theme, `diagrams.yaml` (cards, lifeline map), `exports/` SVG + PNG |
| `data/` | Synthetic pack: `generator/` (spec + generator), `runtime_inputs/` (125 PDFs), `oracle/` (ground truth), `events/`, `schemas/`, `manifest.csv`, `dataset_card.md` |
| `tests/` | `dataset/` (EV-01, EV-02) and `registers/` (EV-03 to EV-05) |
| `docs/evidence/` | JUnit results and environment record read by the report |
| `docs/` | AI log, change log, Kanban board, decisions, outreach kit |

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

### Other commands

```sh
make check                                                  # lint + tests + 80% domain coverage gate
PYTHONPATH=src .venv/bin/python -m solarpath backup FOLDER  # then: restore FOLDER
.venv/bin/python tools/evaluate.py                          # one-time evaluation on the locked acceptance set
```
