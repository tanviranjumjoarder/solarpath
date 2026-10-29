# Reading the acceptance results (written after the frozen run; nothing was changed in response)

Source: `evaluation_A.json` from `tools/evaluate.py`, run once on commit bdc4122 (the same code is commit c32b98d since commit messages were cleaned on 29 Oct 2026; file contents unchanged). These notes explain the numbers; they do not change them.

1. **3 field mismatches, all P08 `dc_kw_stated`.** The documents state "9.88 kW DC"; the oracle's normalized value is the computed array size 9.875 kW. The reader records what the page says, as FR-08 requires. R-04 compares 9.875 with 9.88 inside its 0.01 kW tolerance and raises no flag. The count stays a mismatch under the oracle's definition.
2. **1 missed and 1 false flag, both P20 R-08.** The oracle lists the flag's sources as PMT and CLR, but the CLR email is a supplementary document. Before it arrives the flag cites PMT only (counted as one miss plus one false flag); after it arrives the flag cites PMT and CLR, matching the oracle. The readiness outcome was correct (refused) both times.
3. **P08 after the clarification email:** the date stays Ambiguous until a reviewer corrects it from the email. The evaluation's simulated reviewer makes no corrections, so the flag stays open. That is the intended behaviour (FR-09), not a defect.
4. **P16 after the revision:** the new module-model conflict is raised and readiness becomes Stale, as expected.
5. **False-ready outcomes: 0 of 6.**

Limits: six synthetic packages from one generator. Condition B (GenAI extractor) and condition C (timed manual review) were not run.
