# Architecture and process decisions

| ID | Decision | Reason | Revisit when |
|---|---|---|---|
| ADR-01 | Document Intelligence + Case and Workflow elements (course guide C3) | Central transformation is documents -> reviewed facts -> accountable report, with owned follow-up | A later module needs another canonical pattern |
| ADR-02 | Report composed deterministically; GenAI only drafts explanations (FR-25) | A generated report could state unreviewed facts | Never without a new review guard |
| ADR-03 | One modular Python app: FastAPI + Jinja2 + progressive JavaScript, SQLite, lease-based worker | Server-side authorization per route (FR-02) and real transactions (FR-17) | Multi-user hosting is required |
| ADR-04 | Deterministic reader always available; GenAI adapter off by default | Manual path and cost cap (AIR-08, NFR-12) | Evaluation shows the GenAI adds no value |
| ADR-05 | Hybrid process: plan-driven baselines + incremental delivery + Lean + selected XP | Phase-gated course deliverables with changing rules and AI quality | Course feedback changes deliverables |
| ADR-06 | All SQLite transactions start with BEGIN IMMEDIATE; the worker holds no transaction while extracting | A deferred read-then-write transaction failed with "database is locked" under two concurrent requests (found by the two-reviewer race test) | Multi-user hosting is required |
| ADR-07 | A rule-pack version records sources, applicability and reason; rule LOGIC is code and changes ship as a code release | Interpreting arbitrary rule text at runtime would be unreviewable | A rule DSL is justified |
| ADR-08 | Deviation DV-01 (CR-004): `solarpath.domain` imports the SQLAlchemy models from `solarpath.db`, which PKG-01 says it should not | Services use the mapped classes directly; wrapping them in repositories was out of scope for the term project | Before any second storage back end |

| ADR-09 | Final submission uses the deterministic reader and human review as its demonstrated workflow; optional provider adapters remain mock-validated | No live provider evidence is available; preserve a reproducible local demo without paid services | Authorized live-provider evaluation is completed |
