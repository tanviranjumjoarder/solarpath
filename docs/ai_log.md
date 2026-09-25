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

Runtime provenance for GenAI extraction (AIR-09) will be logged separately by the application.
