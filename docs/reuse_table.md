# Reuse record (SWE-2 p.43-44): fit / license / maintenance / interface / version / fallback

Versions are the ones the tests ran against (`requirements-app.txt`). Licenses are as published by each project; re-check before any redistribution.

| Dependency | Fit | License | Maintenance | Interface | Version | Fallback |
|---|---|---|---|---|---|---|
| FastAPI | Per-route dependencies give server-side role checks (FR-02) | MIT | Active | Python API | 0.162.0 | Starlette directly |
| SQLAlchemy | Transactions and constraints for FR-05/FR-17 | MIT | Active | Python API | 2.1.6 | stdlib sqlite3 |
| Pydantic | Request and extraction schemas | MIT | Active | Python API | 2.14.1 | dataclasses + manual checks |
| pypdf | Encryption, page count, action scan (FR-03) | BSD-3 | Active | Python API | 6.19.0 | pdfplumber/pdfminer for reading only |
| pdfplumber | Page text with positions (source viewer, literal-support check) | MIT | Active | Python API | 0.11.10 (lock) | pypdf text extraction |
| itsdangerous | Signed session cookie | BSD-3 | Active | Python API | 2.2.0 | HMAC from stdlib |
| python-multipart | Required by FastAPI for uploads | Apache-2.0 | Active | Python API | 0.32 | none (needed) |
| ReportLab | Deterministic report PDFs (Increment D) | BSD | Active | Python API | 5.0.1 (lock) | fpdf2 |
| pytest, pytest-cov, Hypothesis | Test-first workflow, coverage, property tests | MIT / MPL-2.0 | Active | CLI | see lock | unittest |
| ruff | Lint | MIT | Active | CLI | 0.17.3 | flake8 |
| uvicorn | Local ASGI server on 127.0.0.1 | BSD-3 | Active | CLI | 0.54.0 | hypercorn |
| scrypt (stdlib hashlib) | Password hashes, no extra package | PSF | stdlib | Python API | 3.12 | argon2-cffi |
| anthropic (Python SDK) | GenAI agents behind a key switch (AIR-08) | MIT | Active | Python API | 2.3.0 | Agents off; deterministic reader and templates |
| Jinja2 | Server-rendered screens, auto-escaping | BSD-3 | Active | Python API | 3.1.6 (lock) | plain string templates |
| Playwright | Keyboard-only browser test with the installed Chrome | Apache-2.0 | Active | Python API | 1.63.0 (lock) | skipped where Chrome is absent |
| pytest-timeout | Stops a hung test instead of hanging CI | MIT | Active | pytest plugin | 2.4.0 | none |
