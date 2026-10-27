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

## Run the application (Increments A-D)

```sh
make setup   # Python 3.12 venv, pinned packages
make run     # seeds demo users (passwords in var/demo_users.txt) and serves http://127.0.0.1:8000
make check   # ruff + tests + 80% coverage gate on solarpath.domain
```

Backup and restore: `python -m solarpath backup DIR` and `python -m solarpath restore DIR`.
