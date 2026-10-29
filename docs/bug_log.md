# Bug log

Every real defect found while building SolarPath, gathered from `docs/retrospective.md`, `docs/ai_log.md` and `docs/decisions.md`. Nothing here is new evidence; each row points back to where it was first recorded. The "Guard" column names the check that would fail if the bug came back. A dash means no single automated check guards it.

Format follows the CodePath AI110 debugging projects (Weeks 1-2): symptom, then cause, then fix, then the test that proves it.

| ID | Found | How it was found | Symptom | Cause | Fix | Guard |
|---|---|---|---|---|---|---|
| BUG-01 | Baseline 2.x (AI-04) | Source verification | Draft rules used a fixed 12 kW threshold and one city checklist | AI candidate not checked against the tariff | Tier 1 = 10 kW AC gross power rating; conflicting city checklists kept as inactive R-X1 | `test_tier1_boundary_gross_power_rating_is_not_rounded`, `test_conflicting_notice_of_commencement_rule_cannot_be_activated` |
| BUG-02 | Baseline 2.x (AI-05) | Pack validator, then review | Prose values lowercased; P23 rounded | Generator text handling | Generator fixed and regenerated | EV-01/EV-02 (`tests/dataset/test_pack.py`) |
| BUG-03 | Baseline 2.x (AI-06) | Measurability check | 6 NFRs had no numeric target | Vague wording | Rewritten with numeric targets | EV-04 (`tests/registers/test_registers.py`) |
| BUG-04 | Baseline 2.x (AI-07) | EV-03 consistency check | CMP-01 missing components; SM-01 missing a transition | Models drawn by hand from the text | Models fixed | EV-03 (`tests/registers/test_registers.py`) |
| BUG-05 | Baseline 2.x (AI-08) | Self-review | Report overstated rule sourcing; one count was hand-typed | Text written ahead of evidence | Claim removed; count read from generated files | Report build reads `docs/evidence/` |
| BUG-06 | Increment A (AI-13) | Tests written first | Every pack PDF should upload; CLR documents were refused | Pack uses a sixth slot, CLR | CLR accepted as a slot (NOTE in change log) | `test_every_pack_pdf_is_accepted` |
| BUG-07 | Increment A (AI-13) | Tests written first | Project state wrong after context was completed | State bug in project service | Code fixed | `test_completing_context_moves_to_processing_and_no_check_passes_before` |
| BUG-08 | Increment A (AI-13) | Route-matrix test QT-02 | New jobs route not covered by authorization matrix | Route added without a matrix row | Matrix row added (the test did its job) | `test_every_content_route_is_in_the_matrix` |
| BUG-09 | Increment B (AI-14) | Oracle comparison, 94 documents | Wrong values from banner text inside form boxes, wrapped lines, two-column text, and the period in "6.72 kW" | Reader assumed simple line layout | Reader handles each layout | `test_reader_matches_oracle_on_dev_and_validation_documents` |
| BUG-10 | Increment C (AI-15) | Rule tests | R-08 and R-11 flags overwrote each other | Flag keys collided | Keys include rule and field | `test_flag_keys_are_stable_across_reevaluation`, `test_flags_equal_the_oracle_on_dev_and_validation` |
| BUG-11 | Increment C (ADR-06) | Two-reviewer race test | "database is locked" with two concurrent requests | Deferred read-then-write SQLite transactions | All transactions BEGIN IMMEDIATE; worker holds no transaction while extracting | `test_two_reviewers_accepting_at_once_create_exactly_one_decision` |
| BUG-12 | Increment D (AI-16) | Tests | Deletion trigger names wrong | Trigger naming | Fixed | `test_admin_deletion_leaves_no_rows_no_files_and_one_tombstone` |
| BUG-13 | Increment D (AI-16) | Tests | Backup copies were read-only, so restore failed | File modes copied from write-once blobs | Fixed | `test_backup_and_restore_return_to_the_checkpoint_and_verify_hashes` |
| BUG-14 | Increment D (AI-16) | Tests | A review helper overwrote a reviewer's correction | Helper replaced instead of appending | Decisions are append-only | `test_rerun_never_overwrites_a_decision`, `test_correction_needs_reason_and_source_and_is_appended` |
| BUG-15 | GUI (AI-17) | Clicking through the screens | A job left in Processing after a crash was recovered only at startup | Recovery ran once at boot | Running worker recovers expired leases | `test_running_worker_recovers_a_job_whose_lease_expired` |
| BUG-16 | GUI (AI-17) | Clicking through the screens | Flags appeared while documents were still being read | Rules evaluated before extraction finished | A document still being read is not checkable, so value rules skip it | `test_no_value_flags_while_documents_are_still_being_read` (added 29 Oct, BUG-21) |
| BUG-17 | GUI (AI-17) | Clicking through the screens | After a failed extraction there was no way to enter values (UR-09) | Manual entry needed an existing observation | Manual entry creates its own run | `test_manual_entry_after_failed_extraction` |
| BUG-18 | Design (DV-01, CR-004) | Conformance test | Domain imports the db package, which PKG-01 forbids | Services use mapped classes directly | Recorded as a deviation, not hidden | `test_import_graph_follows_pkg01_with_the_pinned_deviation` |
| BUG-19 | Work list (29 Oct 2026) | New test failed | Test expected flag field `permit_record`; R-02's field is `slot.PMT` | Test guessed a name instead of reading the rule pack | Test corrected (the bug was in the test, not the code) | `test_unowned_blocking_flag_is_a_warning_not_a_task` |
| BUG-20 | Planted-bug check (29 Oct 2026) | `tools/planted_bugs.py`, PB-04 | Widening the R-04 DC tolerance from 0.01 to 1 kW passed every test | Test gap: no pack project sits near the 0.01 kW boundary | Boundary test added (8.000, 8.010 pass; 8.011, 7.989, 8.500 flag) | `test_r04_tolerance_boundary_is_0_01_kw` |
| BUG-21 | Regression check (29 Oct 2026) | Writing a guard for BUG-16 | No test pinned the BUG-16 fix. The first attempt also expected no flags at all, which was wrong: R-02 rightly fires for a document that was never uploaded | Missing regression test; wrong expectation in the first draft | Test uses P09: no R-11 while jobs are queued, R-11 after extraction and review | `test_no_value_flags_while_documents_are_still_being_read` |
| BUG-22 | CI review (29 Oct 2026) | GitHub Actions, first two CI runs (27 Oct) both failed | Keyboard test timed out at the upload step on Linux Chrome; passed on macOS | Test pressed Enter on a `<select>`, which submits a form on macOS Chrome but not on Linux | Test moves focus to the Upload button and presses Enter (still keyboard only) | `test_keyboard_only_sign_in_create_project_and_upload` on CI |
| BUG-23 | CI review (29 Oct 2026) | GitHub Actions | EV-02 regeneration not byte-identical on Linux for P07-EQS-v1 only | The one 'scan' document is rasterized by pypdfium2, whose pixels differ by OS; the other 124 PDFs and the oracle match byte for byte | On non-macOS runners the scan is checked by its text layer (1 page, doc ID, 'scanned copy'); bytes are still checked on the recorded platform | `test_regeneration_is_byte_identical` |

## Process mistakes (no code defect)

- Increment A: a restore overwrote 17 baseline-2.1 files because a backup step failed silently. Rule since then: check every backup step before the destructive one.
- Increment C: a test run hung for minutes because a worker thread died before a barrier. Rule since then: run new test files with a timeout first.

## Do the tests catch bugs?

`tools/planted_bugs.py` plants bugs one at a time and checks that the guarding tests fail. Results: `docs/evidence/planted_bugs.md`.
