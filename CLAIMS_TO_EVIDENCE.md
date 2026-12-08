# Claims and their evidence

`CLAIMS_TO_EVIDENCE.csv` is the full index: for each finding it gives the value, its role in the analysis plans, the evidence file, the script that checks it, the output file and the verification status. This page summarises it.

Evidence levels (defined in `REPRODUCIBILITY.md`): R1 recomputed from hash-checked run receipts; R2 recomputed from the hash-checked W4 endpoint export; R3 recomputed from job-level exports made on the original VM; R4 recorded in a frozen file and not recomputed.

Roles: "confirmatory" means a primary endpoint of a hash-frozen plan; "secondary" means an interval in a named frozen family; "descriptive" and "exploratory" were not frozen and support no decision.

## Main factorial (W2 on UTP, W4 on UM)

| ID | Finding | Role | Level |
|---|---|---|---|
| C01 | UTP interaction +1.240 (95% CI 1.091, 1.390) | confirmatory | R1 |
| C02 | UTP, even fleet: even ports −0.765 (98.75% CI −0.921, −0.609) | secondary | R1 |
| C03 | UTP, uneven fleet: even ports +0.476 (0.320, 0.631) | secondary | R1 |
| C04 | UTP sign reversal (C02 below 0, C03 above 0) | derived | R1 |
| C05 | UTP fleet placement effect: −1.313 with ports 1/2/3; inconclusive (−0.072) with 2/2/2 | secondary | R1 |
| C06 | UM interaction +1.024 (95% CI 0.875, 1.174) | confirmatory | R2 |
| C07 | UM, even fleet: even ports −0.582 (97.5% CI −0.727, −0.436) | secondary | R2 |
| C08 | UM, uneven fleet: even ports +0.443 (0.318, 0.568) | secondary | R2 |
| C09 | UM crossover supported under the frozen W4 rule | confirmatory rule | R2 |
| C10 | Cell means | descriptive | R1, R2 |
| C11 | Same contrast directions in all 12 scenario-by-dispatcher strata | descriptive | R1, R2 |

## Operating regime

| ID | Finding | Role | Level |
|---|---|---|---|
| C12 | 17.27% of requests unserved on UTP, 49.62% on UM | descriptive | R1, R2, R3 |
| C13 | 169.9 vs 106.1 completions per fleet hour | descriptive | R3 |
| C14 | Loss concentrated in late arrivals (UM: 5.35%, 61.69%, 82.21% by 10-minute cohort) | descriptive | R3 |
| C15 | Two UM depot roles reach only 73–80% of pickups within 480 s; all UTP roles 100% | descriptive | R3; UM static reach re-derived from original inputs |

## Mechanism and side effects

| ID | Finding | Role | Level |
|---|---|---|---|
| C16 | UTP: even ports raise shutdown time at both fleet placements (+0.49, +0.55 points) | secondary | R1 |
| C17 | UTP: even ports cut queue time with an even fleet, raise it with an uneven fleet | secondary | R1 |
| C18 | UM: shutdown rises with even ports at the uneven fleet (+0.24 points) | exploratory | R3 |

## Supporting campaigns

| ID | Finding | Role | Level |
|---|---|---|---|
| C19 | W3: no statistically detectable charging-priority × port-allocation interaction under the tested conditions (−0.010, 95% CI −0.030, 0.009); the interval includes zero and does not establish equivalence | confirmatory, interval includes zero | R1 |
| C20 | W3: even ports −0.59 at an even fleet under both admission rules | secondary | R1 |
| C21 | W1: even ports reduce loss at 150 requests under all four energy models | confirmatory and secondary | R1 |
| C22 | W1: no statistically detectable port effect at 100 requests with E0 (−0.021, 99.17% CI −0.105, 0.063); the interval includes zero and does not establish equivalence | secondary, interval includes zero | R1 |
| C23 | Stress: earlier B − A contrast replicated (−0.701, CI −0.926, −0.475) | confirmatory | R1 |

## Robustness and integrity

| ID | Finding | Role | Level |
|---|---|---|---|
| C24 | Directions hold under bootstrap, sign-flip and Wilcoxon checks | exploratory | R1, R2 |
| C25 | W4 confirmatory seeds are disjoint from historical, pilot and technical seeds | design integrity | R2 |
| C26 | Matched runs share one workload hash in every campaign | design integrity | R1, R2 |
| C27 | Figure-source graphs are the runtime graphs; recovered UM inputs match all 15 recorded hashes | input integrity | hashes |
| C28 | Under E0 the 80% charge threshold is not reached within the cap | model property | R4 |
| C30 | The W4 production code path passed 24 validation-only fixtures; the original pilot test and R18.13b audit both rerun cleanly | technical validation | technical archive |
| C31 | The R21 provenance audit reruns with output identical to the frozen record | provenance integrity | hashes |
| C32 | W2 post-hoc mechanism exports agree with the receipts (112 of 112 C1 checks) | exploratory | R1 vs exports |

## Not supported

C29: the evidence does not support claims that the results hold for other campuses, for other fleet sizes or port budgets, or for real vehicles. Demand is modelled, the energy settings are analogues, and the W4 plan itself rules out claims of generality or of causal network effects.

## Unfavourable and null results kept on purpose

C16 (more shutdown with even ports), C18 (the same on UM, exploratory), C19 and C22 (intervals that include zero; not evidence of equivalence), the inconclusive second half of C05, and the saturated UM regime in C12 and C14 are all part of the record and sit in the same index as the favourable findings.
