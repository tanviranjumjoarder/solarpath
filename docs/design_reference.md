# SolarPath design reference (rules for AI assistants)

This file gives any AI coding assistant working on SolarPath its rules, the way `ByteBites_Design_Reference.md` did in CodePath AI110 Week 3. Attach or paste it before asking for design or code. The author checks every AI output against it before accepting.

## Scope

- SolarPath checks whether a residential rooftop PV package (FPL net metering, Boca Raton, Tier 1, checkpoint CP-FINAL) has the documents and consistent values it needs before the final submission. It **never submits anything** and never decides an external outcome.
- In scope: the five evidence slots (APP, EQS, SLD, PMT, HND) plus CLR correspondence, rule pack RP-1.0, review decisions, tasks, the readiness guard, and internal reports.
- Out of scope unless a change request says otherwise: storage systems, other utilities, payment, installer accounts, and any public hosting.

## Source of truth

1. `registers/requirements.yaml` holds the requirements (FR, NFR, AIR, UR). A feature that is not traced to a requirement ID is not built.
2. `registers/rule_pack/RP-1.0.yaml` holds the rules with source quotes. Rule logic lives in `src/solarpath/domain/rules.py` and ships as a code release (ADR-07).
3. `models/*.puml` are the UML models. If code and model disagree, the conformance tests fail. Fix one of them or record a deviation (for example DV-01 / CR-004). Never silently.

## Classes and layers (keep it this small)

- `domain/` holds all decisions: rules, review, readiness, tasks. `web/` only calls domain functions and renders; `tests/app/test_layers.py` enforces this. `adapters/` holds the optional GenAI clients.
- Do not add new top-level concepts (payment, notification service, user profiles, recommendation engines). In ByteBites, an AI given no rules added 3 classes nobody asked for. The same risk applies here.

## Hard rules

- Interpretation rules (R-06, R-14) may only raise **NeedsConfirmation**, never Blocking.
- The application must never read `data/oracle/` or `data/events/`. The acceptance split (P04, P08, P12, P16, P20, P24) is locked: no tuning on it.
- A task closing never closes a flag. Only new evidence or a review decision does (FR-15).
- Only the readiness guard sets a project to Accepted.
- Review decisions are append-only: correct by adding, never by overwriting.
- No secrets in code. Demo users share the password `solarpath` (synthetic demo only, set by `make demo-setup`); a normal start creates random passwords, git-ignored. The app binds to 127.0.0.1.
- GenAI stays off unless both `ANTHROPIC_API_KEY` and `SOLARPATH_AI=on` are set. Never claim a live AI result: the agents were tested against a fake client only.

## Evidence and honesty

- Every number in a report or README comes from a generated file or a test run, never typed by hand.
- Label claims as Verified, Synthetic, Assumption, Planned or Executed. Unbuilt work goes to a labelled roadmap.
- When a test fails, decide whether the bug is in the test or the code, and say which in `docs/bug_log.md`.

## Working method

- Tests first for new behaviour. Run new test files on their own first: one hung once for minutes.
- CLI before UI: prove domain behaviour in a test or a `python -m solarpath` command before wiring a screen.
- `make check` (ruff, all tests, 80% domain coverage) must pass before a commit.
- Commits are authored by Tanvir Anjum Joarder only. No AI co-author lines.
