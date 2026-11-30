# Final verification - 30 Nov 2026

## Executed for this final package

- Installed requirements-lock.txt and requirements-app.txt in a fresh Python 3.12 virtual environment. Installation succeeded. See final_install.log.
- Ruff passed for src, tests/app and tests/browser.
- A single full suite run completed: **372 passed, 2 skipped, 0 errors/failures**, 1 existing pypdf deprecation warning, 199.80 seconds. Domain coverage **96.60%**, exceeding the 80% gate. See final_check.log and final_junit.xml.
- The full suite included the local Chrome keyboard workflow. The run had the permissions needed to start its local server.
- The two skips are external source-cache checks. Retrieved public source content is not redistributed.
- After updating the diagram register, its targeted checks passed again: **20 passed, 2 skipped**. These are repeated checks, not additional unique tests.
- Downloaded PlantUML 1.2026.8 from the official GitHub release. Used a local Java runtime to regenerate CLS-02 SVG and PNG after adding FlagAck and ExplanationDraft. Visually inspected the result.
- Ran axe-core 4.10.3 against nine desktop Chrome page states: sign-in, coordinator queue, new project, three coordinator project views, reviewer project, maintainer rule packs and administrator settings. **Zero reported violations** for the selected WCAG 2 A/AA and 2.1 AA rules. See final_accessibility.json for per-page passes/incomplete checks. This is not a full accessibility certification.
- Rendered and inspected all 12 final report pages and all 10 presentation slides. Verified native PowerPoint speaker notes contain cues and sources.

## Reproduction

```sh
make setup
make check
```

The clean verification used the same requirements files and an isolated environment. The accessibility command is documented in README.md. The audit creates synthetic temporary data; it never reads normal app credentials or customer records.

## Historical evidence retained, not newly rerun

- Locked acceptance evaluation: 366/369 legible values matched, one missed flag, one false flag, zero false-ready outcomes over six synthetic projects.
- Planted-bug check: 12 of 12 deliberate faults caught.

## Explicit limitations

No live AI provider call, real-user trial, Docker execution or production security assessment was performed. The final report reconciles the stronger proposed RP-1.1 contract with the implemented RP-1.0 baseline. No regulatory-compliance or real-document-accuracy claim is made.

The repository and archive are ready for the author's final review. GitHub publication and course-site submission are separate actions; this record does not claim either has happened.
