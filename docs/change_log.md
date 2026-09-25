# Change log

## CR-001  Baseline 1.0 -> 2.0 (2026-09-25)
Requester: author. Reason: report v1 referenced artifacts and executed checks that were not shipped; scope included modules that would not be built; sources needed re-verification.
- Rebuilt the synthetic pack (125 PDFs) and re-ran all checks; results stored in docs/evidence.
- Removed later platform modules from the promise.
- Re-verified sources; added Rule 25-6.065 F.A.C. (W08); FPL process now 7 steps.
- RP-1.0: 8 -> 13 active rules (+ R-X1 inactive).
- Added FR-25; strengthened FR-08; bound FR-11..13 to fixtures; rewrote NFR-02/07/10/13/15; added NFR-17/18; SWE-3 taxonomy categories; numeric targets everywhere.
- Added UR-01..09 and AIR-01..09.
- Models 15 -> 19 (12 UML types); OBJ-01/COM-01 generated from data.
Impacted: requirements, models, data, tests, report. Previous baseline: SolarPath_Solution_Design_Report.pdf/.docx v1.0 (kept outside this repo).

## CR-002  Baseline 2.0 -> 2.1 (2026-09-26)
Requester: author, after an independent review of the submission PDF.
- Title and checkpoint wording: "before the final FPL net-metering submission" (the FPL application starts at pre-approval).
- R-06 and new R-14 (mechanical sign-off mapped to city STS inspection) raise NeedsConfirmation and never block; R-08 keeps only sourced fields. FR-12, FR-17, NFR-11, AS-04, AS-05, RISK-09, SQ-02, SQ-03, SM-01, ACT-02 and the P22 oracle updated; test added.
- Executed-check table separates EV-01 and EV-02 and states one total.
- Risk register rebuilt full width; CTO answers as a table; boundaries table (Exercise 1 section 3); NFR validation questions (Exercise 3 practice) inside the Measurable Requirement cell.
- OQ-06 closed: no template file exists; Exercise 1 + Exercise 3 structure followed, mapping in Appendix E.
- Supporting package ZIP embedded in the PDF; PDF author metadata set; wide diagrams print rotated.
- Visual redesign (same baseline 2.1): section color system, template checklists, interactive model explorer; CLS-01 split into CLS-01 and CLS-02; OBJ-01 and CTX-01 re-laid out; no rotated pages.

## CR-003  Baseline 2.1 -> 2.2 (2026-09-26)
Requester: author, after scoring the report against the course grading criteria.
- Section 2.1: discovery call with an Assistant General Manager (Member Service), Bangladesh Rural Electrification Board, who reviews net-metering applications from the consumer's application to connection authorization and trains staff on net metering. Notes are paraphrased; name withheld. AS-01, OQ-01 and RISK-07 updated. No FR or NFR changed.
- Section 2: alternatives considered (checklist, FPL portal, SolarAPP+, generic chatbot, installer PM software) and a P12 end-to-end walkthrough linking each step to FRs, models and tests. Cover: reading guide.
- Shortened: model-card table, sequence walkthrough table, CTO table, per-project print table and outreach kit removed from the PDF (kept in the repository); requirement metadata merged into the traceability table.
