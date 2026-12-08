# Campaigns

All campaigns share the operating point unless noted: 12 vehicles, 6 ports over 3 depots, 150 requests released over 1,800 s, 25% initial charge, 480 s pickup deadline, 14,400 s episode cap, greedy and Hungarian dispatch, three demand scenarios. Each campaign's protocol was frozen by SHA-256 before its runs, and the completion receipt and final analysis link back to that hash.

Paths below are relative to `archive/C2_reproducibility_v1/campaigns/` unless stated.

## W1: energy and demand sensitivity (UTP)

- Folder: `W1/`. Protocol SHA-256 03455c2c…
- Cells: `A` (P02/P08/P16, ports 1/2/3), `A_balanced` (same sites, 2/2/2), `B` (P03/P08/P16, 2/2/2), `B_unequal` (P03/P08/P16, 1/2/3). Fleet 4/4/4 throughout.
- Conditions: energy models E0, E1, E2, E3 at 150 requests; E0 and E3 at 100 requests. 6 conditions × 4 cells × 64 seed blocks × 6 runs = 9,216 fresh runs, plus 48 historical replays.
- Primary: `dA(E3,150)` = `A_balanced − A` under E3 at 150 requests. Families: primary (1), energy sensitivity (7), site total (6), operational (8), operating point (6). Bonferroni within each family. Paired t, df = 63.
- Descriptive bootstrap (operating-point family only): 10,000 resamples of whole seed blocks, NumPy PCG64, seed 20261122.
- Energy settings and their sources: `W1/SOURCE_DECISION.md`, `W1/energy_model.py`.

## W2: fleet placement × port allocation (UTP)

- Folder: `W2/`. Protocol SHA-256 df591ebe…
- Cells: the 2 × 2 factorial in `study_overview.md`. Energy model E0.
- 128 seed blocks × 24 runs = 3,072 fresh runs, plus 12 historical replays.
- Primary: interaction, 95% paired t. Secondary service family (4 intervals, 98.75%): port effect at equal fleet, port effect at unequal fleet, and the fleet-placement effect (2/4/6 minus 4/4/4) at each port allocation. Operational family (6 intervals, 99.17%): queue time and shutdown share for the two port effects and their interaction.

## W3: charger admission rule (UTP)

- Folder: `W3/`. Protocol SHA-256 1cc46f6b…
- Cells: `A` and `A_balanced` with first-come admission (`fifo_arrival_tick_vehicle_id`); `A_soc` and `A_balanced_soc` with lowest-charge-first admission (`lowest_soc_then_arrival_tick_vehicle_id`). Fleet 4/4/4. Energy model E0.
- 128 seed blocks, 3,072 fresh runs, 12 replays.
- Primary: `(A_balanced_soc − A_soc) − (A_balanced − A)`, 95%. Secondary service family of 4 at 98.75%; operational family of 6.

## Stress: prospective replication (UTP)

- Folder: `Stress/`. Protocol SHA-256 02c6d9d1…
- Cells: `A`, `A_balanced`, `B`, `B_unequal` (as in W1) and `D2` (P02/P07/P16, 2/2/2). Original simulator settings.
- 128 seed blocks × 5 cells × 6 runs = 3,840 fresh runs, 12 replays.
- Primary: `B − A`, 95%, single interval; the plan's practical reference is 0.5 per 100. Secondary service family of 2 (97.5%), secondary mechanism family of 7.
- Scope stated in the plan: five fixed designs in the original simulator; not a test of selector superiority, of port balance in general, of a pure spatial effect, or of real-world calibration.

## Supporting records (C2 `supporting/`)

- `C1_W2_Posthoc_Reproducibility_v1_REVIEW.zip`: exploratory W2 post-hoc mechanism analyses (port queues, request reasons, timing, charging and SOC), the original scripts, their archived outputs and an export verifier. Exploratory only.
- `UGV_Development_Records_20261120.zip`: records of an earlier selection-replication development study (40,332 completed runs recorded). Historical context; not an input to any reproduced number.
- `UGV_Archive_Mechanism_Results_v1.zip` and `UGV_Stress_Archive_Mechanism_Results_v1.zip`: earlier exploratory mechanism results.
- `UGV_W4_Network_Inputs_v1.zip`: the original UM acquisition and derived inputs.

## W4: factorial on a second network (UM)

- Records: `archive/W4_records/` (approvals, release, analysis record, R20 and R18.13b VM reports), `archive/R18_20_W4_Confirmatory_Candidate_v1/` (production code, preflight, profiles), and `archive/packages/R18_21_W4_Results_Audit_v1/` and `R19_Cross_Network_Results_v1/` (endpoint audit and reconciliation).
- Cells as in W2, with depot roles UM:P05, UM:P02 and UM:P01. Directed routing on the UM graph. Energy model E0.
- 4 pilot seed blocks (96 runs) for feasibility only, excluded from inference. 128 confirmatory seed blocks (3,072 runs). Confirmatory seeds were checked against 640 historical seed values and against the pilot and technical pools; no overlap.
- Primary: interaction, 95%. Secondary: the two port effects, 97.5%. A crossover is claimed only when the equal-fleet interval is entirely negative and the unequal-fleet interval entirely positive; the interaction alone does not establish it.
- Shutdown contrasts for W4 were computed later and are exploratory. They were never in a frozen W4 plan.
- Before the pilot, 24 validation-only fixture runs (one per scenario, cell and dispatcher, one request each) exercised the production code path. Their outputs are in `archive/R18_20_W4_Confirmatory_Candidate_v1/technical_archive_evidence.zip`. They are not research observations and are excluded from inference.
- UM regime audit (post-confirmatory, exploratory): `archive/packages/R22_UM_Regime_Audit_v1/`. Its outputs are the UM job-level exports stored in R22D.

## Campaign results at a glance

Unserved per 100 requests, from `results/tables/`.

| Campaign | Contrast | Estimate | Interval |
|---|---|---|---|
| W1 | `dA(E3,150)` (primary) | −1.104 | 95% −1.315, −0.893 |
| W1 | `dA(E0,150)` | −0.672 | 99.29% −1.007, −0.337 |
| W1 | `dA(E1,150)` | −1.224 | 99.29% −1.575, −0.873 |
| W1 | `dA(E2,150)` | −0.712 | 99.29% −1.012, −0.411 |
| W1 | `dA(E0,100)` | −0.021 | 99.17% −0.105, 0.063 |
| W1 | `dA(E3,100)` | −0.706 | 99.17% −1.041, −0.371 |
| W2 | interaction (primary) | +1.240 | 95% 1.091, 1.390 |
| W2 | port effect, equal fleet | −0.765 | 98.75% −0.921, −0.609 |
| W2 | port effect, unequal fleet | +0.476 | 98.75% 0.320, 0.631 |
| W2 | fleet placement effect, ports 1/2/3 | −1.313 | 98.75% −1.593, −1.032 |
| W2 | fleet placement effect, ports 2/2/2 | −0.072 | 98.75% −0.374, 0.230 |
| W3 | port × admission interaction (primary) | −0.010 | 95% −0.030, 0.009 |
| W3 | port effect, first come | −0.586 | 98.75% −0.757, −0.414 |
| W3 | port effect, lowest charge first | −0.596 | 98.75% −0.767, −0.426 |
| W3 | admission effect, ports 1/2/3 | +0.016 | 98.75% −0.003, 0.034 |
| W3 | admission effect, ports 2/2/2 | +0.005 | 98.75% −0.013, 0.024 |
| Stress | `B − A` (primary) | −0.701 | 95% −0.926, −0.475 |
| Stress | `A_balanced − A` | −0.868 | 97.5% −1.022, −0.715 |
| W4 | interaction (primary) | +1.024 | 95% 0.875, 1.174 |
| W4 | port effect, equal fleet | −0.582 | 97.5% −0.727, −0.436 |
| W4 | port effect, unequal fleet | +0.443 | 97.5% 0.318, 0.568 |

The Stress primary is read directly from `Stress/final_analysis_v1.json` (recomputed from receipts by the campaign verifier); it is not in the R25B summary tables.
