# Contributing

Start with README.md, docs/design_reference.md and registers/requirements.yaml.

1. Open an issue describing the problem, requirement ID and expected behavior.
2. Create a branch with a focused change. Keep decisions in domain/ and HTTP concerns in web/.
3. Add a regression test for a defect or new behavior. Preserve synthetic-only data and human review.
4. Run `make check`. Record any environmental skips honestly.
5. Update affected models, traceability, documentation and validation evidence.
6. Open a pull request explaining the change, test result and limitations. The maintainer reviews it before merging.

Do not commit credentials, personal customer data, var/, .env, source caches or private evaluation inputs. Report suspected vulnerabilities privately as described in SECURITY.md. AI-assisted changes need the same review and tests as other contributions; record material assistance in docs/ai_interactions.md.
