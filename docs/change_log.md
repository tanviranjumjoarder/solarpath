# Change log

Change control for the requirements baseline (see report Appendix D.7).

Each change request records: ID, requester, reason, affected requirements, models, data and tests, re-validation performed, and the approved baseline it replaces. Triggers: a source update or conflict, a model or prompt change, a false-ready result, or a changed checkpoint. Rule-pack changes follow FR-23 (proposer and approver must be different people).

| ID | Date | Requester | Reason | Affected items | Re-validation |
|---|---|---|---|---|---|
| IMPL-A | 2026-10-27 | Author | Final project, Increment A | FR-01 to FR-06, FR-21, NFR-02, NFR-17, NFR-18 now Executed in code | tests/app (44 passed), ruff clean, domain coverage 96% |
| NOTE | 2026-10-27 | Author | Evidence slot CLR (clarification correspondence) exists in the pack; the application accepts it as a sixth slot | FR-03, FR-06 | test_every_pack_pdf_is_accepted |
| IMPL-B | 2026-10-27 | Author | Final project, Increment B | FR-07 to FR-10, FR-20, NFR-03, NFR-07 (deterministic), NFR-09 now Executed in code | tests/app: 228 passed at that point, ruff clean; GenAI adapter and QT-12 Not run (no key) |
| IMPL-C | 2026-10-27 | Author | Final project, Increment C | FR-11 to FR-17, FR-22, FR-24 now Executed in code | tests: 292 passed, ruff clean, domain coverage 97%; HTML UI and NFR-06 Not run |
