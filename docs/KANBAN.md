# Kanban (Lean, WIP: 1 Build + 1 Review)

Updated 18 Nov 2026.

| Backlog | Ready | Build (WIP 1) | Review (WIP 1) | Done |
|---|---|---|---|---|
| Condition B evaluation (GenAI extractor; needs an API key) | CR-005: add ExplanationDraft and FlagAck to CLS-02 (needs PlantUML) | - | Author review of the CodePath lessons pass | Plan, prompt, sources (W01-W08) |
| Condition C evaluation (timed manual review) | Assignment 2 architecture (after SWE-5) | | | Synthetic pack + validator (EV-01, EV-02) |
| Build and run the Dockerfile (Docker not installed) | Stakeholder outreach (send, author) | | | Requirements 2.0, 20 models, report (EV-03, EV-04) |
| axe-core accessibility run (NFR-06) | | | | Increments A-D, screens, agents (fake client), CI |
| | | | | Evaluation on the locked acceptance set (condition A) |
| | | | | Work list CLI, layer test, planted-bug check, bug log (29 Oct) |

Blockers: no API key (condition B and the live AI check), no Docker, no PlantUML on the current machine.

## Checkpoint 2 update

Completed: repeatable demo loading, separate demo workspace commands, non-destructive demonstration instructions, regression coverage and submission guide. Fresh validation is recorded in `docs/evidence/checkpoint_2_validation.md`. Existing backlog items remain open unless explicitly closed above.

## Final submission (30 Nov 2026)

Completed: CR-005 source and rendered class model, repository guidance, final report/presentation and fresh clean-environment validation. Accessibility execution is recorded in final_accessibility.json. Remaining optional evaluation/deployment work is listed in the final report. The earlier table is retained as the historical checkpoint board.

## Final pass (30 Nov 2026, closed)

Done: readiness trace CLI, DEMO-P12, configurable port, recorded demonstration, performance measurement, model card, final report rebuilt from evidence, presentation, README. Still in Backlog (stated as limitations): Condition B (live AI), Condition C (timed manual review), Docker run, RP-1.1 rule release, real-installer trial.
