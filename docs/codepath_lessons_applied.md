# CodePath AI110 lessons applied to SolarPath

The course asked that what we learned in CodePath AI110 (Foundations of AI Engineering, Fall 2026) be used in the SolarPath project. This page maps each lesson to where it shows up here. Items marked *added 29 Oct* or *added 30 Nov* were added in those passes; the rest already existed.

| Week / module | CodePath project | Lesson | Where it is in SolarPath |
|---|---|---|---|
| 1 | Playlist Chaos | Read an unfamiliar, AI-written codebase; ask the AI to explain it; make targeted fixes | README "How the code is organized" (*added 29 Oct*). `docs/bug_log.md` (*added 29 Oct*): 27 bugs, each with symptom, cause, fix and the test that guards it |
| 1 | Playlist Chaos | Do not trust code that "runs": check the behaviour | Oracle comparisons: the reader on 94 documents, the rules on 19 projects (`tests/app/test_reader.py`, `test_rules.py`) |
| 2 | Game Glitch Investigator | Find bugs in AI-generated code; decide whether the bug is in the test or the code | `docs/bug_log.md` BUG-19 and BUG-21 (test was wrong), BUG-20 (test gap) (*added 29 Oct*) |
| 2 | Game Glitch Investigator | Move logic out of the UI so it can be tested | All decisions live in `domain/`. `tests/app/test_layers.py` (*added 29 Oct*) fails if `web/` creates decision rows, sets project or flag states, or uses rule logic |
| 2 | Game Glitch Investigator | Keep fixing until the tests pass, and make sure they would catch the bug | `tools/planted_bugs.py` (*added 29 Oct*) plants 12 bugs and checks each one makes a test fail. Results: `docs/evidence/planted_bugs.md` |
| 2 | Game Glitch Investigator | Session state across reruns | Server-side signed sessions (`security.py`). The readiness guard re-checks versions at the moment of acceptance (FR-17) |
| 3 | ByteBites | Turn a feature request into candidate classes, then a UML diagram | `registers/requirements.yaml`, then CLS-01/CLS-02 and the other 18 models in `models/` |
| 3 | ByteBites | Let the AI draft without rules, review the draft, reject over-engineering | `docs/ai_class_model_draft.md` (*added 29 Oct*): 33-class rule-free draft vs the 21-type final model. Found two real model gaps (CR-005) |
| 3 | ByteBites | Write a design reference file of rules for the AI | `docs/design_reference.md` (*added 29 Oct*) |
| 3 | ByteBites | Tests for the class behaviour | 371 passing tests in `tests/` (29 Oct 2026); `make check` gates commits |
| 4 | PawPal+ | UML draft, then final, kept in step with the code | Conformance tests compare SM-01, SM-02 and PKG-01 with the code (`tests/app/test_conformance.py`); deviation DV-01 is recorded, not hidden |
| 4 | PawPal+ | CLI first: prove the backend in the terminal before the UI | `python -m solarpath worklist` (*added 29 Oct*), plus `demo`, `backup`, `restore` |
| 4 | PawPal+ | Scheduling algorithms: sort by time, filter, conflict warnings that do not crash | `domain/review.worklist` (*added 29 Oct*): soonest due first, owner and project filters, overdue and same-owner-same-day warnings. Also `review.queue` filters and `review.escalations` |
| 4 | PawPal+ | Happy-path and edge-case tests | `tests/app/test_worklist.py` (*added 29 Oct*): empty list, unowned flags, sorting, filters, overdue by injected clock, same-day clash, done tasks, other users' projects, CLI output |
| 4 | PawPal+ | README: Features, Sample Output, Testing with output and confidence, Demo Walkthrough | `README.md` (*added 29 Oct*) |
| 4 | PawPal+ | Agent workflow record and a two-model prompt comparison | `docs/ai_interactions.md` (*added 29 Oct*): Opus vs Sonnet drafting R-06 from its source quote |
| 4 | PawPal+ | Reflection on design choices and AI collaboration | `docs/retrospective.md`, `docs/ai_log.md`, `docs/decisions.md` |
| All | AI Prompting Guide | Specific prompts, verify output, document what was rejected | `docs/ai_log.md` "Decision" column (Accepted / Revised / Rejected) |
| M3 | Mood Machine (Module 3 tinker) | Test held-out "breaker" inputs and write down failures honestly | Locked acceptance set run once; misses explained, not tuned away (`docs/evidence/evaluation_notes.md`); prompt-injection document P19 is flagged, never followed. Limits written up in `docs/model_card.md` (*added 30 Nov*) |
| M3 | Music Recommender (Module 3 show) | Transparent scoring with a reason for every result | Every flag carries its rule, field, sources and next action; `python -m solarpath trace` prints them per rule (*added 30 Nov*) |
| M4 | DocuBot (Module 4 tinker) | Retrieval-only mode must work without the LLM; compare modes | Deterministic reader is the default and needs no key; the AI extractor is a switchable alternative behind the same interface (ADR-04) |
| M4, M5, P4 | DocuBot, BugHound, VibeFinder 2.0 | Call Gemini from a key in the environment; keep an offline mode that works without it | Optional AI supports Anthropic, Gemini (`GEMINI_API_KEY`, as in these projects) or any OpenAI-compatible model; off by default, never switches provider after a failure (`adapters/providers.py`, `tests/app/test_gemini.py`, `tests/app/test_openai_compat.py`) (*added 1 Dec*). SolarPath pins `gemini-3.5-flash-lite` rather than a `-latest` alias, so results stay reproducible. As in VibeFinder 2.0's recorded runs, the live Gemini evaluation was run once and every miss kept (`docs/evidence/evaluation_B.md`) |
| M5 | BugHound (Module 5 tinker) | Guardrails decide when a fix needs a human; reject malformed model output | Model output with unknown keys or invalid schema is quarantined whole; nothing auto-applies, the readiness guard always needs a reviewer (`tests/app/test_agents.py`) |
| P4 | VibeFinder 2.0 (Project 4) | Decision trace saved as Markdown | `python -m solarpath trace DEMO-P12 --out trace.md` (`src/solarpath/domain/trace.py`, `tests/app/test_trace.py`) (*added 30 Nov*) |
| P4 | VibeFinder 2.0 (Project 4) | Self-check on model output before it is shown | Literal-support check on every candidate; explanation drafts with numbers not in the sources fall back to the template |
| P4 | VibeFinder 2.0 (Project 4) | Model card; architecture diagram GitHub can render; sample outputs; demo video | `docs/model_card.md`, Mermaid diagram and sample trace in `README.md`, `docs/demo/SolarPath_demo.mp4` (*added 30 Nov*) |
| P4 | VibeFinder 2.0 (Project 4) | Evaluation harness that runs offline | `tools/evaluate.py` (locked set), `tools/measure_performance.py` (*added 30 Nov*), `tools/planted_bugs.py` |
