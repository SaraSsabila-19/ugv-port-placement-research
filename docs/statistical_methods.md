# Statistical methods

These are the definitions frozen in each campaign's `analysis_plan` (stored inside `protocol.json`, `analysis_plan.json` and `final_analysis_v1.json`, which the verifier requires to be identical). The scripts in this repository apply them as written.

## Unit of analysis

One matched seed block. Within a block, every cell sees the same request workload: the same seed produces the same canonical request file for every cell and dispatcher in a scenario, and the verifier checks that matched jobs share one canonical hash. Individual requests and individual runs are not treated as independent.

## Endpoint

Unserved requests per 100 requests (`unserved_per_100` = 100 × unserved / 150). For each seed block and cell, the endpoint is the equal-weight mean over the 3 demand scenarios and 2 dispatchers.

Episode scale: multiplying by 1.5 converts to requests per 150-request episode (Table03 shows both).

## Contrasts

For the W2 and W4 factorial:

```
equal_fleet   = A_balanced               − A
unequal_fleet = A_balanced_unequal_fleet − A_proportional
interaction   = unequal_fleet − equal_fleet
```

Other campaigns define their own contrasts in the same way (see `campaigns.md`).

## Intervals and decisions

Two-sided paired t intervals over seed blocks (df = 127; df = 63 for W1). Decision rule in the plans: positive if the lower bound is above 0, negative if the upper bound is below 0, otherwise inconclusive.

Multiplicity: Bonferroni within each family that the plan names, not across families. There is no study-wide coverage claim.

| Campaign | Family | Size | Level |
|---|---|---|---|
| W2 | primary interaction | 1 | 95% |
| W2 | secondary service | 4 | 98.75% |
| W2 | operational (queue time, shutdown share) | 6 | 99.17% |
| W4 | primary interaction | 1 | 95% |
| W4 | secondary port effects | 2 | 97.5% |
| W3 | primary / secondary / operational | 1 / 4 / 6 | 95% / 98.75% / 99.17% |
| W1 | primary / energy / site / operational / operating point | 1 / 7 / 6 / 8 / 6 | 95% / 99.29% / 99.17% / 99.375% / 99.17% |
| Stress | primary / secondary service / secondary mechanism | 1 / 2 / 7 | 95% / 97.5% / 99.29% |

Crossover rule (W4 plan, applied to both networks in the summary): a sign reversal is claimed only if the equal-fleet interval lies entirely below 0 and the unequal-fleet interval entirely above 0. The interaction interval alone does not establish it.

## Exploratory analyses

These were added after the frozen analyses. They describe the data and do not replace or adjust any frozen interval or decision.

- Robustness of the six main contrasts (`results/tables/robustness_exploratory.csv`, original script `archive/packages/R22C_Methodology_Corrections_v1_FIX2/evidence/M8_robustness_checks.py`): percentile bootstrap over seed blocks, two-sided sign-flip permutation p-value, Wilcoxon signed-rank p-value, and counts of positive, negative and zero seed contrasts. 20,000 resamples and 20,000 sign vectors, RNG seed 20261207. The smallest attainable sign-flip p-value with 20,000 vectors is 1/20,001 ≈ 5.0e-5, which is what all six contrasts reach. Wilcoxon p-values are sensitive to floating-point ties in the seed contrasts; see `REPRODUCIBILITY.md`.
- W4 shutdown share contrasts (`results/tables/shutdown.csv`, W4 rows): unadjusted 95% intervals.
- Arrival cohorts, depot coverage, scenario-by-dispatcher strata, operating metrics: descriptive only.
- W1 operating-point and W3 service bootstraps recorded inside the frozen analyses are labelled descriptive by their own plans.

## Replays and pilots

Historical replay runs (48 in W1, 12 each in W2, W3 and Stress) check that the archived simulator reproduces earlier runs. They are excluded from all inference. The 96 W4 pilot runs are excluded from W4 inference.
