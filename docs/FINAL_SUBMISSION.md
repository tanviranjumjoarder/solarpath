# Final submission checklist

Tanvir Anjum Joarder · Z23981706 · CEN 4010 Principles of Software Engineering · Fall 2026

## Deliverables (Final Project brief)

| Deliverable | Requirement in the brief | Where it is met |
|---|---|---|
| 1. Solution Design Report | Updates A1/A2; scenario, stakeholders, requirements, architecture, design, implementation, validation, observed behaviour, limitations, traceability; links to repository and demo | `docs/report/out/SolarPath_Final_Solution_Design_Report.pdf` (8 pages: one-picture summary; sections 1–6 with the discovery record, alternatives, state model, course techniques, results and traceability; full supporting details linked separately) |
| 2. Source-code repository | README, LICENSE, contribution guide and other standard files; setup, configuration, run, test; implementation, configuration, tests, docs | `README.md`, `LICENSE`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CHANGELOG.md`, `.github/` (CI, templates), `src/`, `tests/`, `docs/` |
| 3. Running prototype | Bounded end-to-end capability; access by deployment, recording or local instructions; normal and exception paths | Report section 4 and page 1 figure; `docs/demo/SolarPath_demo.mp4` (2-minute explainer) and `docs/demo/SolarPath_full_walkthrough.mp4`; `make setup && make demo-setup && make demo-run`; `docs/demo_script.md` |
| 4. Presentation and portfolio evidence | Problem, value, solution, architecture, validation, AI assistance, limitations, next steps; links | `docs/presentation/SolarPath_Final_Presentation.pptx` (and PDF, with speaker notes); `docs/evidence/` |

## Grading criteria coverage

| Area | Points | Evidence |
|---|---|---|
| Problem reality | 20 | Report Section 1: workflow, stakeholders, discovery summary, scope and scale; seven-question discovery record and evidence/assumption table in docs/report/out/SolarPath_Supporting_Details.pdf |
| Originality | 20 | Report Section 1: differentiation; full sourced comparison in SolarPath_Supporting_Details.pdf |
| Documentation quality | 30 | One coordinated record: report, README, model card, UML models, presentation and recorded demo all use the same IDs, figures and numbers; local test totals are generated from saved evidence; historical results and their limits are identified |
| Technical quality | 30 | Focused end-to-end prototype; 424 passing tests, 96.84% domain coverage, Docker run in CI, automated change control for prompts and the rule pack, real-format test on public documents, AI providers Anthropic/Gemini/OpenAI-compatible with one live Gemini evaluation, locked evaluation, planted-bug check, accessibility audit, measured performance; course techniques applied: requirements baseline and acceptance cases, four model views, design rationale and process fit (Report sections 2–6; detailed worksheets in the supporting companion) |

## Evidence boundaries

[Submission risks and planned pilot](evidence/submission_risks.md) separates verified safeguards from unperformed evaluations. Runtime AI is off by default; one live Gemini run is recorded in [evaluation_B.md](evidence/evaluation_B.md).

## Before submitting

1. Rehearse the demo once from a fresh clone (`make setup`, `make demo-setup`, `make demo-run`).
2. Push the final commits and confirm the GitHub Actions run passes.
3. Make sure the instructor can open the repository (public, or add the instructor as a collaborator).
4. Upload the report PDF and presentation to Canvas and include the repository link.

Never publish `var/`, `.env`, generated passwords or real customer files. The packaging script excludes them.
