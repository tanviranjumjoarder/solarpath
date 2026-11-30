# Increment retrospectives (Scrum-inspired, one author)

## Increment A (27 Oct 2026)
- Went well: writing the 44 tests first exposed the CLR slot and a project-state bug before anything was demoed. The route-matrix test (QT-02) failed when I added the jobs route without covering it, which is what it is for.
- Went badly: while restoring the repo I overwrote 17 baseline-2.1 working files with the committed baseline-2.2 versions without first making the backup I intended (the backup command failed silently). The old content is still in `superseded/v2.1_SolarPath_Supporting_Package_FINAL.zip` and `solarpath 2/`. Rule for next time: check every backup step before the destructive one.
- Known gaps (Medium): no login rate limit; blob is written before the DB commit (an orphan file is possible if the commit fails); upload race is mapped to HTTP 409 but not race-tested; HTML screens are not built (JSON API only).

## Increment B (27 Oct 2026)
- Went well: the oracle comparison on the 94 dev/validation documents found every layout bug (banner text inside form boxes, wrapped lines, a sentence-ending period inside "6.72 kW"). The generator's label table made L1-L3 straightforward.
- Went badly: layout L4 exists only in the locked acceptance split, so it could not be tuned on real pack files; its tests use fresh generator records instead. That also means the 100% result says little about L4.
- Honest limits: the reader knows the generator's wording (template bias, RISK-05). Spans point at the first unused matching occurrence on the page, so the reviewer still confirms the meaning (FR-08). Not built: ClaudeExtractor, manual entry and clarification tasks (offered in the API, built in Increment C).

## Increment C (27 Oct 2026)
- Went well: comparing flags to the oracle on 19 dev/validation projects found the key-collision bug at once. The two-reviewer race test found a real locking problem before any demo.
- Went badly: the first full run hung for minutes because a worker thread died before a barrier; I read it as a deadlock. Lesson: run new test files with a timeout first.
- Limits: all transactions are serialized (single-machine demo, ADR-03). The rule logic knows the pack's field names. No HTML screens yet.

## Increment D (27 Oct 2026)
- Went well: the derived Stale state made FR-19 mostly a consequence of existing logic; report bytes stay untouched because Current/Superseded is computed, not written.
- Went badly: PKG-01 says the domain must not import the db package, and it does. I recorded DV-01 (CR-004) instead of editing the model.
- Not done: HTML screens and the axe-core checks (NFR-06), the Dockerfile was never built, the GenAI extractor, evaluation on the locked acceptance set (EVALUATE mode), Report v3.

## GUI and agents (27 Oct 2026)
- Went well: clicking through the real screens found bugs 300 tests had missed: a job left Processing after a crash was only recovered at startup, flags fired while documents were still being read, and a failed extraction left no way to enter values by hand (UR-09).
- Limits: the GenAI agents have never called the real API (no key). Docker is not installed on this Mac, so the Dockerfile is unbuilt. Accessibility is checked by label and contrast tests, not by axe-core.

## Visual redesign (27 Oct 2026)
- New design system: sidebar shell, icon KPI cards, section tabs, status pills, inline SVG icons (no emoji, no CDN, no web fonts), light and dark themes, reduced-motion support.
- Checked against the ui-ux-pro-max checklist as published in that project's README (the skill itself was not installed: third-party code). Contrast is tested for both themes; layout was checked at 375, 1100 and 1440 px with no horizontal scroll at 375 px.

## CodePath lessons pass (29 Oct 2026)
- Went well: the planted-bug check paid for itself at once. Breaking the R-04 tolerance (0.01 to 1 kW) passed every test, because no pack project sits near the boundary; a boundary test now guards it (BUG-20). The rule-free AI class draft exposed two classes that exist in code but not in CLS-02 (CR-005).
- Went badly: two of my new tests were wrong at first, one with a guessed field name and one with a wrong expectation (BUG-19, BUG-21). Both times I read the code before changing anything, and the code was right.
- Limits: the work list reads data only; it is a command-line view, not a screen. The model comparison used two Claude models only.

## Workspace hardening and merge (27-29 Oct 2026)
- Went well: the evening workspace work removed every crash found by feeding malformed form values, and kept users' entries after an error.
- Went badly: that work was never committed, and the CodePath pass on 29 Oct was first built from GitHub without it. The two were merged, with a full backup made first. Rule since then: commit at the end of every working session, and always ask which local copy is current before changing anything.
- The merge review found two rules that lived only in the screen code (re-run guard, project search). Both now live in `domain/` and are used by the API too.


## Checkpoint 2 preparation (18 Nov 2026)
- Found: the demonstration instructions deleted the normal data folder, and repeated demo loading created duplicate projects.
- Changed: demo setup now reuses coordinator-owned demo projects; separate Make targets keep rehearsal data under var/demo. Existing documents and edited project information are preserved by a regression test.
- Submission: added a short current report and a single setup/validation guide. Previously recorded synthetic acceptance results and remaining evaluation gaps are stated explicitly.

## Final preparation (30 Nov 2026)
- Completed a clean dependency installation and a single full test run, including Chrome. Regenerated the missing-class model and executed an automated accessibility audit over nine page states.
- The corrected Assignment 2 appendix was broader than the implemented rules. The final report makes the RP-1.0/RP-1.1 difference explicit instead of treating the proposal as completed behavior.
- Added a final report, presentation with notes, full functional traceability and repository contribution/security/license guidance. See final_validation.md for fresh evidence and limitations.

## Final submission pass (30 Nov 2026)
- Went well: recording the walkthrough with a script found nothing broken, and it turned the demo into evidence anyone can re-run. Measuring NFR-07 and NFR-08 over 30 runs replaced two assertions with numbers.
- Went badly: the first final report was a short summary that pointed at other files instead of showing the evidence, and it did not separate planned from implemented per requirement. Rebuilding it from the evidence files fixed that, and removed every hand-typed count.
- Changed: Assignment 2 promised a P12 walkthrough demo that the demo set did not include; DEMO-P12 and the read-only trace command now cover it.
- Next time: keep the final report builder running from the first increment so the report grows with the code.
