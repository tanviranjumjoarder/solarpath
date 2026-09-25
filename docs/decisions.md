# Architecture and process decisions

| ID | Decision | Reason | Revisit when |
|---|---|---|---|
| ADR-01 | Document Intelligence + Case and Workflow elements (course guide C3) | Central transformation is documents -> reviewed facts -> accountable report, with owned follow-up | A later module needs another canonical pattern |
| ADR-02 | Report composed deterministically; GenAI only drafts explanations (FR-25) | A generated report could state unreviewed facts | Never without a new review guard |
| ADR-03 | One modular Python app: FastAPI + Jinja2 + HTMX, SQLite, lease-based worker | Server-side authorization per route (FR-02) and real transactions (FR-17) | Multi-user hosting is required |
| ADR-04 | Deterministic reader always available; GenAI adapter off by default | Manual path and cost cap (AIR-08, NFR-12) | Evaluation shows the GenAI adds no value |
| ADR-05 | Hybrid process: plan-driven baselines + incremental delivery + Lean + selected XP | Phase-gated course deliverables with changing rules and AI quality | Course feedback changes deliverables |
