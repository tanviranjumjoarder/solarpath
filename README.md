# SolarPath

**Evidence review for residential solar project documents.** SolarPath helps a coordinator organize a package, find missing or inconsistent information, assign follow-up work and obtain a human review before an external submission. It never submits to FPL, certifies equipment or grants permission to operate.

Final course prototype by **Tanvir Anjum Joarder**, CEN5035 / CEN4010, Fall 2026.

## Start here

- [Final Solution Design Report](docs/report/out/SolarPath_Final_Solution_Design_Report.pdf)
- [Final presentation](docs/presentation/SolarPath_Final_Presentation.pptx)
- [Demonstration walkthrough](docs/demo_script.md)
- [Final validation evidence](docs/evidence/final_validation.md)
- [Requirement-to-code/test map](docs/traceability.csv)
- [Submission checklist](docs/FINAL_SUBMISSION.md)

![Synthetic project queue](docs/evidence/screenshots/coordinator1-ui.png)

## What the prototype does

1. Create a project with its context and authorized members.
2. Validate PDF uploads and retain immutable document versions.
3. Extract candidate values with page references. Missing or unsupported values stay explicit.
4. Apply the bounded RP-1.0 rules and flag missing evidence or conflicting details.
5. Assign follow-up work and let a reviewer accept, correct or reject candidates.
6. Accept internal readiness only through the guard, then export an immutable report. Later changes trigger re-review.

The local deterministic reader and manual review form the demonstrated workflow. Optional AI adapters draft candidates, slot suggestions and explanations behind an explicit switch. Their controls are tested with a fake provider; live model accuracy is unverified. AI never approves readiness.

## Architecture

One modular Python application serves the HTML workspace and JSON API. Both call domain services, which use SQLAlchemy with SQLite and immutable local PDF files. A background worker processes extraction jobs using leases and bounded retries. Optional provider adapters stay outside the domain layer.

```text
Coordinator / Reviewer / Maintainer / Administrator
                         |
             Browser UI or JSON API
                         |
        Access checks + domain services + worker
                /                         \
       SQLite and PDF files        Reader / optional AI adapter
```

See [architecture decisions](docs/decisions.md), [models](models/) and the final report for tradeoffs, interfaces and the declared domain-to-database dependency.

## Requirements and setup

Use **Python 3.12**, a terminal, and internet access for the first dependency installation. Tests that exercise a real browser require Google Chrome. The local app itself needs no paid API or Docker.

```sh
git clone https://github.com/tanviranjumjoarder/solarpath.git
cd solarpath
make setup
make demo-setup
make demo-run
```

For an extracted submission ZIP, enter its `SolarPath` folder and start at `make setup`. If Python 3.12 has a different command: `make setup PYTHON=/path/to/python3.12`.

Open **http://127.0.0.1:8000/ui**. Stop another server on port 8000 before starting. Demo credentials are generated locally in `var/demo/demo_users.txt`. The roles are coordinator1, coordinator2, reviewer1, maintainer1 and admin1. Never upload this password file.

`make demo-setup` is repeatable and preserves the five projects and their review progress. `make demo-run` uses `var/demo/`. `make run` uses the normal `var/` workspace. Neither demo command deletes the normal workspace.

### Without make (including Windows)

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt -r requirements-app.txt
```

On Windows use `py -3.12 -m venv .venv` and `.venv\Scripts\python.exe` in place of `.venv/bin/python`. Set `PYTHONPATH=src` and `SOLARPATH_DATA_DIR=var/demo` in your shell, then run `.venv/bin/python -m solarpath demo` and `.venv/bin/python -m solarpath run`. In PowerShell set environment values with `$env:PYTHONPATH="src"` and `$env:SOLARPATH_DATA_DIR="var/demo"`. Windows instructions are provided but were not executed in the final verification.

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `SOLARPATH_DATA_DIR` | Database, blobs and generated credentials | `var` |
| `SOLARPATH_SECRET_KEY` | Session-signing secret | Generated and saved privately when absent |
| `SOLARPATH_AI` | Explicitly enable optional provider calls | `off` |
| `ANTHROPIC_API_KEY` | Optional provider credential | Unset |
| `SOLARPATH_AI_MODEL` | Provider model choice | Adapter-defined model |

The application reads environment variables; `.env.example` is a reference, not an automatically loaded configuration file. Do not enable live AI until the model identifier, SDK contract and price table have been verified against the provider. The bundled adapter is mock-validated and its historical model/pricing assumptions are not a current provider guarantee.

## Test and evaluate

```sh
make check
.venv/bin/python -m pytest tests/app/test_demo_setup.py -q
PYTHONPATH=src .venv/bin/python -m solarpath worklist
```

`make check` runs Ruff, the full test suite and an 80% domain-coverage gate. See [final evidence](docs/evidence/final_validation.md) for the actual fresh results and skips. The acceptance evaluation and planted-bug results are retained separately in `docs/evidence/`. The acceptance split is locked; do not tune the implementation on those examples or repeatedly evaluate to select a favorable result.

For the optional automated accessibility check, download axe-core 4.10.3 from its official distribution, then run `PYTHONPATH=src .venv/bin/python tools/audit_accessibility.py /path/to/axe.min.js`. It creates temporary synthetic data, opens local Chrome and writes page-level findings. A zero-violation result covers the audited states only.

## Demonstrate

See [the walkthrough](docs/demo_script.md). Show DEMO-P05 for missing permit evidence, DEMO-P09 for conflicting addresses, DEMO-P01 for reviewed internal readiness, and DEMO-P15 for a revision that makes a previous decision stale. Explain why closing a task does not close a finding.

## Data, safety and limitations

All bundled project PDFs are synthetic educational inputs. The application must never read the oracle or event fixtures. Only tests/evaluation tools use those folders. Public sources are cited in the source register but the retrieved source cache is not redistributed.

The final prototype implements the RP-1.0 baseline. The corrected Assignment 2 report proposed an RP-1.1 contract with stronger service-rating, inspection, revision and retention rules; those changes are explicitly deferred in the final report and are not claimed as implemented. Do not interpret internal readiness as utility approval or regulatory compliance.

Limits: no live-provider validation, real installer trial, measured user time savings or production deployment. Docker is supplied but not executed in this environment. The local reader is tuned to synthetic document wording. Review [security guidance](SECURITY.md) before considering any external deployment.

## Repository map

| Path | Contents |
|---|---|
| `src/solarpath/` | App, domain rules, web UI, worker, optional AI adapters |
| `tests/` | Application, browser, dataset and register checks |
| `registers/` | Requirements, rule pack and source register |
| `models/` | PlantUML sources and rendered diagrams |
| `data/` | Synthetic PDFs, generation tools and evaluation fixtures |
| `docs/` | Reports, presentation, traceability, evidence and process records |
| `tools/` | Evaluation, accessibility, diagram/report and packaging utilities |

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and the [MIT license](LICENSE). Third-party dependencies retain their own licenses; see [reuse records](docs/reuse_table.md). Historical reports and source quotations retain their original attribution.

Repository: https://github.com/tanviranjumjoarder/solarpath
