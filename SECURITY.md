# Security and privacy

SolarPath is a local educational prototype using synthetic documents. Bind the server to 127.0.0.1 and keep demo credentials private. It has not undergone a production penetration test and is not intended for public deployment with customer records.

Project membership and role checks protect routes. Signed sessions, CSRF checks, upload restrictions, document hashes and append-only decisions support the review workflow. The optional AI adapters send document text only when explicitly enabled; the final demonstration leaves them off.

Do not publish vulnerability details, credentials or customer data in public issues. Use GitHub's private vulnerability reporting if available, or contact the repository owner privately to arrange a secure report. Include steps to reproduce using synthetic data, expected behavior and affected version.

Before public hosting, add deployment-grade authentication/rate limits, transport security, operational monitoring, backup scheduling and a reviewed data-retention policy. No claim of production readiness is made.
