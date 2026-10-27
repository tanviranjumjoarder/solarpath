Name: Tanvir Anjum Joarder
Z Number: Z23981706
Course: CEN5035 001 18075 — Software Engineering | Fall 2026

# SolarPath demo script (about 5 minutes)

Instructor: Dr Fernando Koch. Draft for Tanvir to rehearse and edit; every step below was run on the local build.

**Before the demo**
```sh
rm -rf var
PYTHONPATH=src .venv/bin/python -m solarpath demo
make run
```
The demo sign-in passwords are in `var/demo_users.txt`. Open http://127.0.0.1:8000.

| Time | Who signs in | What to show | What to say |
|---|---|---|---|
| 0:00 | — | The red banner | All data is synthetic. SolarPath checks evidence before the FPL submission; it never submits anything. |
| 0:20 | coordinator1 | Queue: five projects, states as text | Each project's state comes from the rules, not from a person typing it. |
| 0:50 | coordinator1 | DEMO-P05: the R-02 flag, then assign a task with an owner and due date | A missing permit record blocks readiness. Closing the task does not close the flag. |
| 1:40 | coordinator1 | DEMO-P09: the R-11 conflict with both addresses side by side | No winner is picked; a reviewer decides, with a source. |
| 2:20 | reviewer1 | DEMO-P01: open a value's page link (highlighted text), accept the values, accept readiness | Every value links to the page it came from. The guard re-checks versions at the moment of acceptance. |
| 3:20 | reviewer1 | Download the report | Internal-only label, exclusions, document hashes, external statuses Unknown. |
| 3:50 | coordinator1 | DEMO-P15: upload the supplementary EQS v2 as a revision | Readiness becomes Stale; the old report keeps its exact bytes; a re-review task appears. |
| 4:30 | admin1 | Settings: AI off, no automatic backups | The GenAI agents run only with an API key and a cost cap. Without a key, the deterministic reader and manual entry still work. |

**Do not claim in the demo:** accuracy on real installer documents, any live AI result (the agents were tested against a fake client only), or any interview beyond the BREB discovery call.
