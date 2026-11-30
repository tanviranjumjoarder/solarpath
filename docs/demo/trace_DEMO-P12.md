# Readiness trace: DEMO-P12

State **Blocked** · rule pack RP-1.0 · 36 required value(s) awaiting a reviewer decision

| Slot | Version | File | SHA-256 (first 12) |
|---|---|---|---|
| APP | v1 | P12-APP-v1.pdf | `c4593aae15d9` |
| EQS | v1 | P12-EQS-v1.pdf | `04d0932a6fd6` |
| HND | v1 | P12-HND-v1.pdf | `569b3f1f3e05` |
| PMT | v1 | P12-PMT-v1.pdf | `535499b392f2` |
| SLD | v1 | P12-SLD-v1.pdf | `08abcbe94f8e` |

| Rule | Check | Result | Finding and sources |
|---|---|---|---|
| R-01 | Pilot context applies | Pass | — |
| R-02 | Required evidence slots present | Pass | — |
| R-03 | Value and source status | Pass | — |
| R-04 | DC arithmetic and units | Blocking | dc_kw_stated: R-04: 22 x 400 W = 8.8 kW but SLD states 8.00 kW. Next action: reconcile the count, rating and stated size. (SLD p.1: 8.00 kW DC) |
| R-05 | Tier 1 by gross power rating | Pass | — |
| R-06 | Ninety percent of service rating | Pass | — |
| R-07 | Annual sizing limit | Pass | — |
| R-08 | Permit and electrical-inspection evidence fields | Pass | — |
| R-09 | Inverter listing and utility-interactive statement | Pass | — |
| R-10 | Pre-approval and agreement recorded | Pass | — |
| R-11 | Cross-document consistency | Blocking | module_count: R-11: module_count differs between EQS, SLD. Both values are kept; the reviewer decides with a source. (EQS p.1: 20; SLD p.1: 22) |
| R-12 | Current versions and complete review (readiness guard) | Guard | checked by the readiness guard inside the acceptance transaction |
| R-13 | Internal and external decisions stay separate | Guard | readiness never writes city, FPL, meter or permission-to-operate status |
| R-14 | Mechanical sign-off mapped to the city solar-attachment inspection | Pass | — |

## Readiness guard

- unreviewed_observations: 36
- open_flag: R-04 dc_kw_stated (Blocking)
- open_flag: R-11 module_count (Blocking)

_Read-only trace. Internal readiness is not FPL approval or permission to operate._
