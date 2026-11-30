# Final submission checklist

Tanvir Anjum Joarder · Z23981706 · CEN 4010 Principles of Software Engineering · Fall 2026

## Deliverables (Final Project brief)

| Deliverable | Requirement in the brief | Where it is met |
|---|---|---|
| 1. Solution Design Report | Updates A1/A2; scenario, stakeholders, requirements, architecture, design, implementation, validation, observed behaviour, limitations, traceability; links to repository and demo | `docs/report/out/SolarPath_Final_Solution_Design_Report.pdf` (Sections 1 to 14) |
| 2. Source-code repository | README, LICENSE, contribution guide and other standard files; setup, configuration, run, test; implementation, configuration, tests, docs | `README.md`, `LICENSE`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CHANGELOG.md`, `.github/` (CI, templates), `src/`, `tests/`, `docs/` |
| 3. Running prototype | Bounded end-to-end capability; access by deployment, recording or local instructions; normal and exception paths | Report Section 9; `docs/demo/SolarPath_demo.mp4`; `make setup && make demo-setup && make demo-run`; `docs/demo_script.md` |
| 4. Presentation and portfolio evidence | Problem, value, solution, architecture, validation, AI assistance, limitations, next steps; links | `docs/presentation/SolarPath_Final_Presentation.pptx` (and PDF, with speaker notes); `docs/evidence/` |

## Grading criteria coverage

| Area | Points | Evidence |
|---|---|---|
| Problem reality | 20 | Report Section 2 and 2.1: real FPL workflow and rule, discovery call with a utility net-metering reviewer, stakeholders and impact |
| Originality | 20 | Report Section 2.2: five alternatives and what is different (citations not answers, versioned rules as data, explicit uncertainty, guarded human decision) |
| Documentation quality | 30 | One coordinated record: report, README, model card, UML models, presentation and recorded demo all use the same IDs, figures and numbers; numbers are generated from evidence |
| Technical quality | 30 | Focused end-to-end prototype; 379 passing tests, 96.71% domain coverage, locked evaluation, planted-bug check, accessibility audit, measured performance; SWE-1 to SWE-5 techniques applied (Report Sections 4 to 8) |

## Before submitting

1. Rehearse the demo once from a fresh clone (`make setup`, `make demo-setup`, `make demo-run`).
2. Push the final commits and confirm the GitHub Actions run passes.
3. Make sure the instructor can open the repository (public, or add the instructor as a collaborator).
4. Upload the report PDF and presentation to Canvas and include the repository link.

Never publish `var/`, `.env`, generated passwords or real customer files. The packaging script excludes them.
