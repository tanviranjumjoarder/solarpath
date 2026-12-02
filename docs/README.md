# Documentation index

| I want to… | Open |
|---|---|
| Read the final submission | [report/out/SolarPath_Final_Solution_Design_Report.pdf](report/out/SolarPath_Final_Solution_Design_Report.pdf) |
| Set it up, configure it, read the evidence | [GUIDE.md](GUIDE.md) |
| See the prototype working | [demo/SolarPath_demo.mp4](https://github.com/tanviranjumjoarder/solarpath/raw/main/docs/demo/SolarPath_demo.mp4) (2-minute explainer), [full walkthrough](https://github.com/tanviranjumjoarder/solarpath/raw/main/docs/demo/SolarPath_full_walkthrough.mp4), [demo/screens/](demo/screens/), [demo_script.md](demo_script.md) |
| Present the project | [presentation/](presentation/) (slides with speaker notes) |
| Check the evidence | [evidence/final_validation.md](evidence/final_validation.md) and the files it links |
| Trace a requirement to code and tests | [traceability.csv](traceability.csv), [../registers/requirements.yaml](../registers/requirements.yaml) |
| Understand a design decision | [decisions.md](decisions.md) (ADR-01 to ADR-09), [design_reference.md](design_reference.md) |
| See how the AI parts behave and fail | [model_card.md](model_card.md) |
| See how AI was used to build it | [ai_log.md](ai_log.md), [ai_interactions.md](ai_interactions.md), [ai_class_model_draft.md](ai_class_model_draft.md) |
| See what changed and why | [change_log.md](change_log.md), [bug_log.md](bug_log.md), [retrospective.md](retrospective.md), [KANBAN.md](KANBAN.md) |
| See how CodePath AI110 lessons were applied | [codepath_lessons_applied.md](codepath_lessons_applied.md) |
| Check third-party reuse | [reuse_table.md](reuse_table.md) |
| Read the earlier course baselines | [report/out/SolarPath_Solution_Design_Report.pdf](report/out/SolarPath_Solution_Design_Report.pdf) (Assignment 1), [history/SolarPath_Assignment2_Submitted.pdf](history/SolarPath_Assignment2_Submitted.pdf) (Assignment 2), [history/](history/) (self-review and Checkpoint 2) |
| Reach installers for feedback | [outreach/outreach_kit.md](outreach/outreach_kit.md) |

Regenerate the generated documents from the repository root:

```bash
PYTHONPATH=src .venv/bin/python tools/record_demo.py          # docs/demo/ (needs Google Chrome)
PYTHONPATH=src .venv/bin/python tools/measure_performance.py  # docs/evidence/performance.md
PYTHONPATH=src .venv/bin/python tools/build_final_report.py   # docs/report/out/ (needs Google Chrome)
```
