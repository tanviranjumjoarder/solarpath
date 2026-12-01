# Submission risks and release boundaries

Status: 1 December 2026. This records evidence and limits; it is not a predicted grade.

| Risk | Mitigation and evidence | Remaining boundary |
|---|---|---|
| Optional AI mistaken for validated model performance | Runtime AI is off by default. The no-network evaluation caught 32 planted unsupported values (evaluation_B_mock.md). One live Gemini run on the locked projects matched 284 of 369 values, cited none off its page and marked no project wrongly ready (evaluation_B.md); on public documents it read 7 of 8 plan-set values (realformat_live.md). | One model, one run, six synthetic projects and three public documents. A computed total passed the source check by coincidence; reviewers remain the control. Anthropic and OpenAI-compatible paths are contract-tested only. |
| Synthetic scores generalized to real documents | Keep the locked six-project benchmark and its original 366/369 score unchanged. Report the shared generator and P08/P20 discrepancies. Require source review before accepting values. | No real-installer trial, real-layout accuracy estimate or measured time saving. |
| Outdated CI used to support current code | Re-run the full local suite and publish the code for a fresh Linux CI run; record the verified run in final_validation.md. | A passing CI run establishes only its named revision and automated checks. |
| Supporting evidence missing from GitHub | Include both supporting PDFs/HTML, report sources, tests and saved evidence in the published submission. Check report repository targets against tracked files. | Localhost is accessible only on the machine running the app; use the recording or setup instructions for grading. |
| Spending threshold described as a hard ceiling | Document the actual pre-call check against recorded daily project costs; leave AI off. | An in-flight call can exceed the threshold. The evaluation budget also checks between projects; it is not a guaranteed billing maximum. |

## Small real-document pilot — planned, not conducted

1. Obtain permission from two US installer staff. Agree on a small set of de-identified completed packages from at least two independent document sources. Exclude customer identifiers from the repository and any external AI service.
2. Before testing, have a reviewer record expected field values, source pages, missing items, conflicts and readiness decisions. Keep these packages separate from the frozen synthetic benchmark; do not tune on the pilot test set.
3. Ask each participant to upload, correct a value, resolve a conflict and re-review a changed document. Record completion, errors, assistance needed and comments. Compare manual and SolarPath review times using different matched packages and alternate task order; disclose the small sample and learning effects.
4. Record field agreement, unsupported values, missed/extra blocking flags, false-ready outcomes, review time and upload/report latency. Include every package and failure; do not drop difficult cases.
5. Stop the pilot on any false-ready outcome, access-control failure or silent source/version mismatch. Fix and test with a new held-out package before proceeding. Zero failures in this small pilot still does not establish production safety or a population failure rate.

## Gate before optional live AI

A separate explicit decision, an authorized credential and provider-side spending controls are required before any paid test. Verify the current model and prices against the [provider model documentation](https://platform.claude.com/docs/en/models/overview), use synthetic documents first, record model/prompt versions, failures, token usage and actual cost, and report the same benchmark denominators without changing the frozen baseline. Source support remains a provenance check, not proof of meaning. Human acceptance remains mandatory.

## Submission versus deployment

The course prototype can be assessed through its local demo, recording, code and evidence. It is not a production deployment: real-user validation, production authentication/security review, Docker/Windows verification and live AI beyond one Gemini run remain outside the demonstrated scope. No new interviews, observations or test outcomes are claimed here.
