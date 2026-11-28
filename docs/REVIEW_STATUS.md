# WattWise 2.1 — review status

Original frozen candidate SHA-256: `b0f84ae73476bbeb28b841e932c33d304643a7d8a76ea1f721e8c4fdf68d8d37`.

Independent Windows review (28 November 2026): 27 pass, 1 fail, 10 pending acceptance criteria. The reviewer recorded 106/106 regression executions, 1,000 differential comparisons (500 inputs in two modes), 50 additional independent scenarios, 399 completable-prefix lower-bound checks, 5,526 replayed events and 180 expert-system goal/context checks. All 19 protected files matched the approved baseline. These figures describe the original candidate; the GitHub package updates documentation only and preserves executable source and tests byte-for-byte.

## Open issues

- Material recommendation-copy issue: Overview can advise checking for a lower-priced start even when the appliance is already at its cheapest time or every start is infeasible. A* and the proof engine return the correct results; the wording is misleading. The correction is not included in 2.1.
- The original README described an earlier theme-only freeze. The GitHub README now accurately describes 2.1.
- Actual offline browser rendering, keyboard accessibility, desktop/narrow visual verification and owner acceptance remain pending.
- Detailed lecturer rubric, individual contribution documentation and final academic deliverables remain separate.

The public package is an academic candidate, not a claim of completed acceptance. No raw private logs, course PDFs, dependency wheels or machine-specific evidence are included.
