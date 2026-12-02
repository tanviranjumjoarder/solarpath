# SolarPath demo script (about 5 minutes)

Tanvir Anjum Joarder · CEN 5035-001 / CEN 4010-001: Software Engineering (CRN 18075) · Fall 2026 · Instructor: Dr Fernando Koch

The same walkthrough is recorded in [demo/SolarPath_full_walkthrough.mp4](https://github.com/tanviranjumjoarder/solarpath/raw/main/docs/demo/SolarPath_full_walkthrough.mp4) (8 min 46 s,
with chapter cards and a live Gemini chapter); [demo/SolarPath_demo.mp4](https://github.com/tanviranjumjoarder/solarpath/raw/main/docs/demo/SolarPath_demo.mp4) is the 2-minute explainer. Use the recording as a backup if the live demo fails.

**Before the demo**

```bash
make demo-setup
make demo-run          # or: SOLARPATH_PORT=8010 make demo-run if port 8000 is busy
```

Passwords are in `var/demo/demo_users.txt`. Open http://127.0.0.1:8000/ui. Demo data lives in `var/demo/` and repeated
setup keeps your progress; for a clean rehearsal point `SOLARPATH_DATA_DIR` at a new folder instead of deleting data.

| Time | Who | What to show | What to say |
|---|---|---|---|
| 0:00 | — | The red banner | All data is synthetic. SolarPath checks the evidence before the FPL submission; it never submits anything. |
| 0:20 | coordinator1 | Queue: six projects, states as text | Each state comes from the rules, not from someone typing it. |
| 0:45 | coordinator1 | DEMO-P05: R-02 flag; assign a task with owner and due date; mark it done | A missing permit record blocks readiness. Closing the task does not close the flag; only evidence can. |
| 1:30 | coordinator1 | DEMO-P05: upload `data/runtime_inputs/P05/P05-PMT-v1.pdf` to slot PMT | The late document is validated, hashed, versioned and read. R-02 passes. |
| 1:55 | coordinator1 | DEMO-P09, then DEMO-P12 flags | P09: two addresses, both sources, no winner. P12 is the Assignment 2 walkthrough: 22 × 400 W = 8.8 kW against 8.00 kW stated, and 20 vs 22 modules. |
| 2:30 | coordinator1 | Upload any non-PDF file renamed .pdf | Exception path: refused with a reason; nothing is stored. |
| 2:45 | reviewer1 | DEMO-P01: click a value's page link | Every value links to its page; the highlighted span proves it is there. |
| 3:10 | reviewer1 | Accept values per document with a reason; acknowledge any NeedsConfirmation; accept readiness | The guard re-checks every condition inside one transaction. |
| 3:40 | reviewer1 | Reports: download the report | Internal-only label, exclusions, document hashes; FPL status stays Unknown. |
| 4:00 | coordinator1 | DEMO-P15 (after a reviewer accepted it): upload `P15-EQS-v2.pdf` as a revision | Readiness becomes Stale, a re-review task appears, and the old report keeps its exact bytes. |
| 4:30 | admin1 | Settings: AI off | The optional agents run only with a key and a cost cap. The deterministic reader and manual entry always work. |
| 4:40 | admin1, then coordinator1 | Optional, needs a Gemini key: start with `SOLARPATH_AI=on SOLARPATH_AI_PROVIDER=gemini GEMINI_API_KEY=...`; upload an EQS to a new project | Gemini proposes values; each must be printed on the page it cites, and all start Unreviewed. In the one measured run it matched 284 of 369 values, none off its page, none wrongly ready. |
| 5:00 | terminal | `PYTHONPATH=src SOLARPATH_DATA_DIR=var/demo .venv/bin/python -m solarpath trace DEMO-P12` | The same reasoning, rule by rule, without the browser. |

**Do not claim:** accuracy on real installer documents, AI results beyond the one recorded Gemini run
(docs/evidence/evaluation_B.md), measured time savings, or any interview beyond the BREB discovery call.
