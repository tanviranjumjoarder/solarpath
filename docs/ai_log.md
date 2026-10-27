# Development AI log

Tools: ChatGPT (early ideation, per the author's notes); Claude (Anthropic) in the Claude Code desktop app, 24-25 Sep 2026. The author directed the work and is responsible for the submitted content.

| ID | Task | AI candidate | Decision | Validation / reason |
|---|---|---|---|---|
| AI-01 | Problem ideation | 16 ideas incl. PBS billing review | Revised | Chose US solar interconnection so the instructor can verify the context |
| AI-02 | Evidence audit of the draft text | Found draft sentences citing a pack and executed checks before they existed | Accepted | Pack built and every check run before any result entered the report |
| AI-03 | Source verification | Retrieved W01-W08, C2, C3; FPL 7-step process; Rule 25-6.065 text | Accepted | EV-05 checks quotes; hashes recorded |
| AI-04 | Rule candidates | Fixed 12 kW threshold; single city checklist | Rejected | Tier 1 = 10 kW AC GPR; city checklists conflict, R-X1 inactive |
| AI-05 | Generator | Generator, spec, oracle | Revised | Validator caught lowercased prose values; review caught P23 rounding |
| AI-06 | Requirements | 25 FR, 18 NFR, UR, AIR | Revised | Measurability test flagged 6 NFRs; rewritten with numeric targets |
| AI-07 | UML | 19 PlantUML models | Revised | EV-03 found missing CMP-01 components and SM-01 transition; fixed; ACT-01 and PKG-01 narrowed for print legibility |
| AI-08 | Report | HTML/PDF report | Revised | Self-review removed overstated rule-sourcing claim and a hand-typed count |
| AI-12 | Visual redesign | Rotated pages for wide diagrams | Rejected | Portrait only: class model split into CLS-01/CLS-02, OBJ-01 and CTX-01 re-laid out |
| AI-10 | Independent review of the report | Five must-fix items (risk table, check total, title wording, interpretation rules blocking, package not attached) | Accepted | All fixed before submission; a test enforces that interpretation rules never block |
| AI-09 | Brief compliance audit | Four gaps: inputs/outputs/review/escalation table, quantified delay, info vs control arrows, buildability | Accepted | Fixed; buildability enforced by an EV-04 test |
| AI-13 | Increment A code and tests (Claude Code, 27 Oct 2026) | Tests written first (44), then FastAPI/SQLAlchemy implementation | Revised | First run: 40/44 passed. Failures: pack uses a sixth slot CLR (code fixed), project state bug (code fixed), route missing from QT-02 matrix (test fixed, the check worked), one wrong test assertion (test fixed). Limits: no rate limiting, upload race handled by 409 but not race-tested |
| AI-14 | Increment B: reader, pipeline, worker (Claude Code, 27 Oct 2026) | DeterministicReader, schema/quarantine, literal-support, units, lease-based worker, about 135 more tests | Revised | Reader matches the oracle on 100% of 94 dev/validation documents (115 checks) after fixing wrapped-line, banner and two-column text bugs; L4 prose tested only on fresh generator records. Disclosure: while designing I printed text of P04 (acceptance) APP/EQS/PMT to see layout L4; no value was tuned on it and no acceptance document was run through the reader. ClaudeExtractor not built (no API key). Reader is template-aware (RISK-05) |
| AI-15 | Increment C: rule engine, flags, decisions, tasks, readiness guard, milestones, queue (Claude Code, 27 Oct 2026) | RP-1.0 as pure functions, oracle comparison on 19 dev/validation projects, BEGIN IMMEDIATE guard, about 65 more tests | Revised | Found and fixed: flag-key collision between R-08 and R-11 (tests caught it), concurrent writers failing with 'database is locked' (all transactions now BEGIN IMMEDIATE, worker holds no transaction during extraction). Locked acceptance projects not used. Not built: HTML screens (JSON API only), so NFR-06 axe-core checks are Not run |
| AI-16 | Increment D: reports, staleness, rule-pack control, explanation drafts, deletion, backup/restore, conformance (Claude Code, 27 Oct 2026) | ReportLab snapshot, derived Stale state, RulePackVersion, template/mock explanation drafts, admin deletion, backup CLI, SM-01/SM-02/PKG-01 conformance tests, 21 more tests | Revised | Found by tests: deletion trigger names, read-only backup copies, and a review helper that overwrote a correction. Deviation DV-01 (domain imports db) recorded as CR-004, not hidden. AI explanation path exercised only with a scripted mock; no real model was called |

Runtime provenance for GenAI extraction (AIR-09) will be logged separately by the application.
