# Changelog

Notable changes by release. The detailed change-control record, with re-validation for each change, is
[docs/change_log.md](docs/change_log.md).

## 1.0.0 (2026-11-30) Final Project submission
- Optional AI providers: Anthropic, Google Gemini or any OpenAI-compatible endpoint (including a local server), selected
  explicitly; same prompts and checks for all.
- Real-format test on public documents (`tools/evaluate_realformat.py`), with labels checked against each page.
- One live AI evaluation with Google Gemini (`tools/run_live_gemini.py`): 284 of 369 values exact on the locked
  projects, none off its cited page, none wrongly ready; 7 of 8 values on a public plan set.
- One-picture summary (`docs/figures/`), animated in the README; 1 min 51 s explainer video; report shortened to 6
  pages. The 8 min 46 s walkthrough with a live Gemini chapter is kept as `docs/demo/SolarPath_full_walkthrough.mp4`.
- Read-only readiness trace: `python -m solarpath trace <project>` prints every RP-1.0 rule result with page citations
  and the readiness guard's reasons.
- DEMO-P12 added to the demo set (the Assignment 2 module-count and DC-arithmetic walkthrough).
- `--port` and `SOLARPATH_PORT` for `run`.
- Recorded, captioned demonstration and per-step screenshots (`tools/record_demo.py`).
- Measured NFR-07 and NFR-08 over 30 runs (`tools/measure_performance.py`).
- Final Solution Design Report rebuilt from the evidence files; model card; presentation.
- `tools/evaluate_ai.py`: condition B (AI extractor) on the locked projects, with a no-network mode and a spending cap.
- Refusal fallback is sent only to models that support it (not Claude Haiku 5.5).
- Problem scale from the Florida PSC net-metering reports; report references section; report, slides and
  checklist cross-references aligned.

## 0.9.0 (2026-11-18) Checkpoint 2
- Repeatable, non-destructive demo setup in `var/demo/`; CLS-02 completed with FlagAck and ExplanationDraft.

## 0.8.0 (2026-10-29) CodePath lessons pass
- Work list CLI, layer-separation test, planted-bug check, bug log, design reference; first passing CI run.

## 0.7.0 (2026-10-27) Increments A to D and the workspace
- Evidence foundation, candidate extraction, review and coordination, reports and evolution; HTML workspace; optional
  AI agents behind a switch; locked acceptance evaluation.
