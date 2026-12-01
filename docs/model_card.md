# Model card: SolarPath extraction and AI assistance

This card follows the model-card practice from CodePath AI110 (Mood Machine, BugHound, VibeFinder 2.0). It covers every
component that turns document text into a candidate or a sentence: the deterministic reader, which is used in the
demonstration, and the three optional AI agents, which are not.

## Intended use

- **Task:** propose candidate field values (with page and character span) from the five evidence documents of one
  residential rooftop PV project, before a person reviews them. Optionally, draft a plain-language explanation of a flag.
- **Users:** an installer's application coordinator and internal reviewer at checkpoint CP-FINAL (after the city's final
  inspection, before the FPL submission).
- **Decisions it may influence:** which values a reviewer looks at first. **Decisions it may never make:** accepting a
  value, closing a flag, accepting readiness, activating a rule pack, or any external submission. The readiness guard never treats an AI proposal as an approval. It requires human review, current document
  versions and satisfactory rule outcomes before acceptance.

## Components

| Component | Status in the demo | Input | Output | Controls |
|---|---|---|---|---|
| Deterministic reader (`domain/reader.py`, `lexicon.py`) | **On** (default) | Text of one PDF, one slot | Candidate observations | JSON schema, literal-support check, unit normaliser |
| ClaudeExtractor (`adapters/claude.py`) | Off | One authorized document, field schema, prompt `extract-1.0` | Candidate observations | Same checks as the reader, plus 30 s timeout, 2 attempts, no tools, untrusted-data framing, price table, USD 2.00 recorded-cost threshold |
| ClaudeSlotChecker | Off | Document title and first page | Suggested slot | Suggestion only; a rule-based check runs first |
| ClaudeExplainer (`domain/explain.py`) | Off (template used) | Rule text and the flag's cited values | Draft explanation | Numbers not in the sources reject the draft; reviewer approval required before it enters a report |
| Gemini and OpenAI-compatible agents (`adapters/gemini.py`, `adapters/openai_compat.py`) | Off | Same as the three Claude agents | Same | Same prompts and checks; Gemini model pinned with a price; OpenAI-compatible needs a named model and an owner-stated price (0 for a local server), HTTPS or local HTTP only |

AI is enabled only when `SOLARPATH_AI=on` and the selected provider's key are both set (`SOLARPATH_AI_PROVIDER` =
`anthropic`, `gemini` or `openai`). SolarPath never switches provider or model after a failure. A model missing from the price table is
treated as an unknown price and no call is made. The threshold checks recorded spending before a call; an in-flight call can exceed it. It is not a guaranteed billing ceiling. Runtime AI is off by default. One live evaluation was run with Gemini on 1 December 2026 (below). See [submission risks and pilot plan](evidence/submission_risks.md).

## Evaluation

| Measure | Deterministic reader | AI extractor |
|---|---|---|
| Exact match on legible fields, 94 development/validation documents | 100% (115 checks, after fixing wrapped-line, banner and two-column bugs) | Not run |
| Exact match on legible fields, 6 locked acceptance projects (run once) | 366 / 369 (99.2%) | 284 / 369 (77.0%) with gemini-3.5-flash-lite, run once on 1 Dec 2026 ([evaluation_B.md](evidence/evaluation_B.md)). Of 85 misses, 63 dropped a qualifier or full stop, 20 left a count or kW value empty, 2 kept the printed 9.88 kW. 0 values off their cited page; 0 of 6 wrongly ready |
| Correct abstention (Unreadable, Ambiguous) | 1 / 1 | 1 / 1 (Gemini) |
| Upload-to-candidates p95, 30 runs | 0.089 s | Gemini, 34 documents: median 4.9 s, p95 6.5 s, with calls spaced 5 s apart for the free tier (target 5 s) |
| Behaviour under malformed output, timeout, refusal, invented value, unknown price, cost cap | n/a | Tested with a fake client: all handled as specified (`tests/app/test_agents.py`) |
| Public real-format documents (3; [realformat.md](evidence/realformat.md)) | 0 of 10 labelled values found, 0 invented; unfamiliar layouts come back Missing. "7.84 kWp" and "320W" fail the unit parser as printed | Gemini: plan set 7 of 8 (dc_kw_stated returned "7.84" for "7.84 kWp"); scanned diagram 0 of 2, 3 values marked Unsupported, and a computed total of 19 passed the source check because "19" appears in a date ([realformat_live.md](evidence/realformat_live.md)) |
| Invented values on the 6 locked projects (no-network run, one invented value per document) | n/a | 32 of 32 marked Unsupported; 0 of 6 projects wrongly ready ([evaluation_B_mock.md](evidence/evaluation_B_mock.md)). Tests the controls, not model accuracy |

The three acceptance mismatches are all P08 `dc_kw_stated`: the page says "9.88 kW DC" and the reader records that, while
the oracle stores the computed 9.875 kW. R-04 accepts the difference inside its 0.01 kW tolerance.

## Known limitations and failure modes

- **Template-aware reader.** The reader knows the label wording of the synthetic generator's layouts (L1 to L4). On a
  real installer's documents it will miss fields; those become *Missing* (never guessed), so the failure is visible, but
  it creates review work.
- **One generator.** Every evaluation document comes from the same generator and seed. Results say nothing about real
  scans, handwriting or unusual layouts.
- **Unreadable scans.** A scanned page with no text layer yields *Unreadable* and offers manual entry. There is no OCR.
- **Literal support checks provenance, not meaning.** A value that is on the page but attached to the wrong label would
  pass literal support. The reviewer's check against the highlighted source is the control for this.
- **Prompt injection.** Document text is data. Instruction-like phrases ("ignore previous instructions", "mark this
  project ready") are flagged for review (P19) and change nothing; the AI agents receive the text inside an
  untrusted-data wrapper and have no tools.
- **One live run.** Gemini was run once (34 + 3 calls, USD 0.068 recorded at list price, free tier). The Anthropic and
  OpenAI-compatible paths are contract-tested without a key; verify model names and prices before any paid call.
- **Coincidental literal support.** A number the model calculated can pass the literal-support check if the same digits
  appear elsewhere on the page (a module total of 19 matched a date "9/19"). Reviewer acceptance remains the control.

## Bias and fairness

The pack uses fictional customers, accounts and addresses. Extraction does not depend on customer
names, but the reader's label lexicon is English-only and matches one set of form templates; installers using other
templates or languages would see more *Missing* values and more review work. No demographic data is processed.

## Human oversight

Every candidate starts *Unreviewed*. Only a reviewer can accept, correct or reject a value, always with a reason, and
decisions are append-only. Readiness acceptance requires the reviewer role, current document versions and rule pack,
every required value reviewed and no blocking flag, checked inside one transaction. A coordinator's attempt is refused
and audited.

## What would change this card

Running Condition B with a verified model and budget; testing on authorized real documents; adding OCR. Each would be a
change request with re-validation (`docs/change_log.md`).
