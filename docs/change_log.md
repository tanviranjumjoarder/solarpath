# Change log

Change control for the requirements baseline (see report Appendix D.7).

Each change request records: ID, requester, reason, affected requirements, models, data and tests, re-validation performed, and the approved baseline it replaces. Triggers: a source update or conflict, a model or prompt change, a false-ready result, or a changed checkpoint. Rule-pack changes follow FR-23 (proposer and approver must be different people).

| ID | Date | Requester | Reason | Affected items | Re-validation |
|---|---|---|---|---|---|
| IMPL-A | 2026-10-27 | Author | Final project, Increment A | FR-01 to FR-06, FR-21, NFR-02, NFR-17, NFR-18 now Executed in code | tests/app (44 passed), ruff clean, domain coverage 96% |
| NOTE | 2026-10-27 | Author | Evidence slot CLR (clarification correspondence) exists in the pack; the application accepts it as a sixth slot | FR-03, FR-06 | test_every_pack_pdf_is_accepted |
| IMPL-B | 2026-10-27 | Author | Final project, Increment B | FR-07 to FR-10, FR-20, NFR-03, NFR-07 (deterministic), NFR-09 now Executed in code | tests/app: 228 passed at that point, ruff clean; GenAI adapter and QT-12 Not run (no key) |
| IMPL-C | 2026-10-27 | Author | Final project, Increment C | FR-11 to FR-17, FR-22, FR-24 now Executed in code | tests: 292 passed, ruff clean, domain coverage 97%; HTML UI and NFR-06 Not run |
| CR-004 | 2026-10-27 | Author | PKG-01 deviation DV-01: domain imports db models | PKG-01 note "domain imports nothing from db"; conformance test pins the deviation (domain may import db, never web or adapters) | tests/app/test_conformance.py |
| IMPL-D | 2026-10-27 | Author | Final project, Increment D | FR-18, FR-19, FR-23, FR-25, NFR-08, NFR-13, NFR-14 (partly), NFR-15 now Executed in code | tests: 313 passed, 2 skipped, ruff clean, domain coverage 97% |
| IMPL-GUI | 2026-10-27 | Author | Screens, GenAI agents behind a key switch, manual entry, CI, evaluation; visual redesign | UR-09, NFR-06 (label and contrast tests only), AIR-01 to AIR-09 (fake client only) | tests: 346 passed, 2 skipped (re-run 29 Oct 2026), ruff clean, domain coverage 94.5%; acceptance evaluation in `docs/evidence/evaluation.md` |
| IMPL-E | 2026-10-29 | Author | CodePath lessons pass: work list (CLI view over FR-16 tasks and FR-24 queue data), layer-separation test, planted-bug check, two regression tests | FR-16, FR-24 (no requirement text changed) | tests: 363 passed, 2 skipped, ruff clean, domain coverage 96.5%; planted-bug check 10 of 10 caught |
| CR-005 | 2026-10-29 | Author (found by the rule-free AI class draft) | CLS-02 does not draw `ExplanationDraft` (FR-25) or `FlagAck` (FR-15), which exist in `db.py` | CLS-02, EV-03 | Closed 2026-11-30: both classes added; SVG and PNG regenerated with PlantUML 1.2026.8 |
| CI-FIX | 2026-10-29 | Author | CI had never passed: two tests depended on macOS behaviour (BUG-22, BUG-23) | NFR-17 (CI), EV-02 wording: byte-identical on the recorded platform; scan document checked by text elsewhere | GitHub Actions run 40817870612: ruff clean, 363 passed, 2 skipped (first passing CI run) |
| UI-HARD | 2026-10-27 (committed 29 Oct) | Author | Browser workspace hardening and polish: session payload checks, safe form parsing, search, kept entries, value filters, upload feedback, labels | FR-02, FR-20, FR-24, NFR-06, UR-09 | 6 new tests (BUG-24) |
| MERGE-1 | 2026-10-29 | Author | Re-run rule and project search moved from the screens into the domain; queue task vs hint split | FR-20, FR-24 | tests: 371 passed, 2 skipped, ruff clean, domain coverage 96.6%; planted-bug check 12 of 12 caught |

| CP2-DEMO | 2026-11-18 | Author request via Codex | Repeated demo loading duplicated projects; demo instructions deleted normal data | demo loader, Makefile, demo script, checkpoint guide | regression: repeat setup preserves project IDs, document count and edited project information; see docs/evidence/checkpoint_2_validation.md |

| FINAL-1 | 2026-11-30 | Author request via Codex | Final submission alignment | CLS-02 now includes FlagAck and ExplanationDraft; architecture wording corrected; repository license/contribution/security guidance; portable setup and Docker demo assets | See docs/evidence/final_validation.md |
| FINAL-2 | 2026-11-30 | Author | Final submission against the brief and grading criteria: A2 promised a P12 walkthrough demo and measured NFR-07/08; the report did not separate planned from implemented per requirement | demo.py (DEMO-P12), new domain/trace.py and `trace` CLI, `--port`/SOLARPATH_PORT, tools/record_demo.py, tools/measure_performance.py, final report rebuilt from evidence, model card, README, repository tidy (history/ folder; course brief removed from the repository) | tests: 379 passed, 2 skipped, ruff clean, domain coverage 96.71%; performance.md (NFR-07 p95 0.089 s, NFR-08 p95 0.005 s); recorded demo |
| FINAL-3 | 2026-11-30 | Author | Final report too long and hard to read | Report rewritten (17 to 10 pages), two new diagrams shared by report, README and slides, tighter screenshots from tools/record_demo.py | Report rebuilt from the same evidence files; no code or test change |
