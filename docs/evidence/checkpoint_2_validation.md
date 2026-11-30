# Checkpoint 2 verification - 18 Nov 2026

## Fresh checks

- Ruff: all checks passed for src, tests/app and tests/browser after the changes.
- Full suite: 370 passed, 2 skipped; the browser test could not bind its localhost server in the restricted execution environment. Domain coverage: 96.60% (80% gate passed). This initial command returned nonzero because of that environment error.
- Targeted rerun with local server/browser access: browser keyboard workflow and new repeated-demo regression both passed (2 passed in 5.92 seconds).
- Combined result: 372 distinct passing tests, 2 skipped. This is an aggregate of the full run and targeted rerun, not a claim that one full invocation returned 372 passed.
- Skips: two source-cache checks require external source files that are not redistributed.
- One existing warning: the PDF test fixture uses deprecated pypdf add_js.
- CLI smoke check: invoking demo setup twice in a separate temporary workspace returned [1, 2, 3, 4, 5] both times.
- Make targets: inspected expanded commands to confirm demo-setup and demo-run both use var/demo.
- PDF: three pages rendered and visually reviewed; identification and checkpoint label retained.

## Evidence files

`checkpoint_2_suite.log`: original full-suite output, including the local server restriction.  
`checkpoint_2_browser.log`: successful targeted rerun.

## Changes verified

The new regression checks that a second demo setup preserves project IDs, document count and an edited project alias. Existing tests cover access controls, uploads, extraction, rules, reviewer decisions, reports, tasks, backup/restore and keyboard navigation.

## Recorded results, not rerun here

The earlier acceptance evaluation reports 366/369 exact legible values, one missed flag, one false flag and zero false-ready outcomes across six synthetic projects. The earlier planted-bug check caught 12/12 deliberate faults. These historical results are not represented as new runs.

## Remaining limits

No live AI calls, Docker execution, axe-core audit or real-user trial was performed. The existing CLS-02 diagram update remains pending. No remote GitHub push or course-site submission was performed.
