# AI interactions (CodePath AI110 format)

The long-running record of every AI contribution is `docs/ai_log.md` (AI-01 to AI-19). This file adds the two structured write-ups from CodePath AI110 Week 4 (PawPal+): an agent-workflow record and a two-model prompt comparison. The project rules any AI must follow are in `docs/design_reference.md`.

---

## Agent workflow: CodePath lessons pass (29 Oct 2026)

**What task did I give the agent?**
Check SolarPath against what CodePath AI110 Weeks 1-4 teach (debugging AI code, separating logic from UI, design-first with AI drafts, CLI-first and scheduling algorithms, README and reflection standards) and add what is missing, without changing the submitted Assignment 1 report.

**What did the agent do?**

- New code: `domain/review.worklist` and the `python -m solarpath worklist` command (sorting, filters, overdue and same-day warnings, unowned blocking flags).
- New tests: `tests/app/test_worklist.py` (8), `tests/app/test_layers.py` (3), and two regression tests in `tests/app/test_rules.py` (R-04 tolerance boundary, five cases; no value flags while documents are still being read).
- New tools: `tools/planted_bugs.py` (plants bugs one at a time (12 after the merge) and checks the tests fail) and `tools/worklist_demo.py` (reproducible sample output).
- New documents: `docs/bug_log.md`, `docs/design_reference.md`, `docs/ai_class_model_draft.md`, this file, `docs/codepath_lessons_applied.md`. README: Features, code map, Sample Output, Testing (with confidence), Demo Walkthrough.
- Updated: README status line (it still said "no HTML screens yet"), `docs/KANBAN.md` (it still showed Increments B-D in the backlog), `docs/change_log.md`, `docs/ai_log.md`, `docs/retrospective.md`.
- Commands run: `make check`, the new test files on their own first, `tools/planted_bugs.py`, `tools/worklist_demo.py`.

**What had to be verified or fixed by hand?**

- A new worklist test guessed the R-02 flag field as `permit_record`; the rule pack uses `slot.PMT`. The test was wrong, not the code (BUG-19).
- The first regression test for BUG-16 expected no flags at all while documents were queued. That was wrong: R-02 correctly fires for a document that was never uploaded. The test was rewritten around P09's R-11 conflict (BUG-21).
- The planted-bug check found a real test gap. Widening the R-04 tolerance from 0.01 to 1 kW passed every test, because no pack project sits near the boundary. A boundary test was added (BUG-20).
- GitHub CI had failed on both of its runs (27 Oct). Two tests relied on macOS behaviour: Enter on a dropdown submitting a form, and byte-identical rasterized scan pixels. Both tests were fixed without weakening them on the recorded platform (BUG-22, BUG-23).
- The rule-free class-model draft showed that CLS-02 does not draw `ExplanationDraft` or `FlagAck`, though both exist in `db.py`. Recorded as CR-005 (open: PlantUML is not installed on this machine, so the diagrams were not re-rendered).

---

## Prompt comparison: drafting rule R-06 from its source quote

Same prompt to two models, with no file access. The prompt gave the severity and kind definitions, the field names, one example rule (R-05), and the verbatim W03 quote "does not exceed 90% of the Customer’s utility distribution service rating". It asked for the R-06 YAML entry and up to 5 reasons. Both were run on 29 Oct 2026 as Claude Code agents. The existing R-06 in `registers/rule_pack/RP-1.0.yaml` (baseline 2.x) is the reference.

| | Option A | Option B |
|-|----------|----------|
| **Model / tool used** | Claude Opus (Claude Code agent) | Claude Sonnet (Claude Code agent) |
| **Prompt** | Identical (above) | Identical (above) |
| **Response summary** | `kind: interpretation`, `severity: NeedsConfirmation`. Converts the rating at a nominal 240 V and treats kVA as kW. Missing `service_amps` gives **Review**; a missing or non-120/240 V `service_voltage` also gives Review. | `kind: interpretation`, `severity: NeedsConfirmation`. Multiplies `service_amps x service_voltage` and does **not** assume 240 V. Missing amps or voltage: "not evaluated", raised as **NeedsConfirmation**. |
| **What was useful** | Named the main open question for FPL: does "service rating" mean the customer's main breaker or the utility's drop or transformer? Worked out that in Tier 1 the rule can only fire below about 46 A (10 / (0.9 x 0.24)). So in practice it mostly catches a misread amp value. | Missing data handled the same way as the existing R-06 (NeedsConfirmation, never a silent pass). Refused to assume a voltage. |
| **Problems noticed** | Missing data gives Review, which is a weaker severity than the one RP-1.0 uses for an unconfirmed interpretation, and not the one the pack's definitions point to. It would also need a second severity value on the rule. | Depends on a `service_voltage` value from the form. If it is missing, every project gets an open item. The existing R-06 avoids this by stating its 120/240 V assumption. Longer `check` text. |
| **Decision** | Not adopted; the 46 A insight is recorded below | Not adopted; it confirms the existing missing-data choice |

**Which approach did I use in the final implementation and why?**
Neither draft replaced R-06. The existing rule already combines the better half of each: the 240 V single-phase interpretation (like Opus, stated as a project interpretation) and NeedsConfirmation for a missing rating (like Sonnet). Both models independently chose `interpretation` and `NeedsConfirmation`, which supports the baseline decision that R-06 must never block. The useful new point was Opus's 46 A threshold. It explains why R-06 rarely fires on real Tier 1 homes, and it belongs with open question OQ-05 (how FPL determines the service rating). Only Claude models were available in this environment, so this is a two-model comparison within one vendor.

## Checkpoint 2 preparation (18 Nov 2026, Codex)
User request: make proper project updates and prepare it for submission. Reviewed the local source, demo instructions, backlog and recorded evidence. Implemented repeatable demo loading and separate demo commands, added a regression test, and prepared checkpoint documentation. Validation results are recorded in docs/evidence/checkpoint_2_validation.md. No live AI evaluation or stakeholder communication was performed.

## Final submission preparation (30 Nov 2026, Codex)
The author asked to complete the project and assemble a final ZIP. Codex reviewed the final assignment brief, existing implementation, requirements, tests and previous evidence. Work includes diagram synchronization, setup and repository documentation, an updated implementation report, presentation and archive validation. Generated material remains subject to author review. The final validation record distinguishes fresh execution from historical results and mock-provider checks from live calls. No stakeholder statements, live-provider results or external approvals were invented.
