# SolarPath - Checkpoint 2 submission guide

Tanvir Anjum Joarder | Z23981706  
CEN5035 001 18075 - Software Engineering | Fall 2026

## What to submit

Upload `docs/report/out/SolarPath_Checkpoint_2_Short_Report.pdf` for Question 5. It is the concise current progress report; the older full Solution Design Report is background material, not the updated checkpoint summary.

Repository: https://github.com/tanviranjumjoarder/solarpath  
Local access: http://127.0.0.1:8000/ui (only on the computer running the server).

## Start the demonstration

Requires Python 3.12. From the project folder:

```sh
make setup
make demo-setup
make demo-run
```

Use the generated accounts in `var/demo/demo_users.txt`. Passwords are generated locally and are not included in the submission package. Stop an existing server on port 8000 before starting the demo. The normal `make run` uses `var/`; these demo commands use `var/demo/` so the existing project work is preserved.

Repeated demo setup reuses the five existing coordinator-owned demo projects and preserves their documents and changes. It does not reset a rehearsal. For a separate fresh rehearsal, use a new folder:

```sh
SOLARPATH_DATA_DIR=var/rehearsal-2 PYTHONPATH=src .venv/bin/python -m solarpath demo
SOLARPATH_DATA_DIR=var/rehearsal-2 PYTHONPATH=src .venv/bin/python -m solarpath run
```

## What is implemented

- Document upload validation, duplicate detection and version history.
- Document value extraction with page references and human review.
- Rules that identify missing evidence and inconsistent details.
- Tasks with owners and due dates; project search and progress views.
- Internal readiness checks, saved reports and re-review after revisions.
- Separate coordinator, reviewer, maintainer and administrator permissions.

Follow `docs/demo_script.md` to demonstrate missing evidence, conflicting addresses, reviewer acceptance, and a later revision. SolarPath does not submit to or approve on behalf of FPL or the city.

## Checkpoint 2 changes

- Made repeated demo loading reuse coordinator-owned projects instead of creating duplicates.
- Added isolated demo setup and run commands.
- Removed the data-deletion step from the demo instructions.
- Added a regression test verifying repeated setup preserves documents and edited project information.
- Updated the brief report and this submission guide.

## Validation and remaining work

Fresh verification is recorded in `docs/evidence/checkpoint_2_validation.md`.

The previously recorded acceptance evaluation used six synthetic projects: 366/369 legible values matched (99.2%), one expected flag was missed, one false flag was produced, and no false-ready result occurred among those six projects. These results do not establish real-document accuracy or time savings.

Live AI calls, Docker execution, an axe-core accessibility audit, wider document testing and user feedback remain pending. The CLS-02 diagram still needs its two documented missing classes (ExplanationDraft and FlagAck) and regenerated exports. These are disclosed follow-up tasks, not completed features. The local prototype is suitable for a course checkpoint demonstration; it is not presented as a production release.

## Reproduce checks

```sh
make check
.venv/bin/python -m pytest tests/app/test_demo_setup.py -q
```

The first command runs lint, tests and the 80% domain coverage gate. The second focuses on the repeated-demo regression. No real AI API call is needed.
