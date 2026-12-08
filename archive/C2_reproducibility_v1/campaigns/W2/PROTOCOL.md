# W2 candidate protocol: charging-port allocation × initial fleet placement

Status: proposed, requires independent review of this kit and the exact VM-materialized protocol hash before any demand simulation. Separate from W1, the original selection study, the stress factorial, and all other papers. Never amend prior completed campaigns or active W1. This candidate uses only frozen historical input metadata, not W1 extension outcomes.

## Question and rationale

The completed stress factorial established a fixed-layout port contrast for A's sites (25% start, 150 requests, 12 vehicles, four initially assigned to each of three depots). Unequal 1/2/3 ports under 4/4/4 vehicles imply uneven initial capacity per vehicle. W2 tests whether the service effect of balancing ports changes when the initial fleet is instead placed 2/4/6. It identifies an interaction in this simulator and named operating point, not a universally optimal port or vehicle assignment. No assumptions about the direction of W1 results or W2 results enter the design. This study does not rerun selection, alter dispatch or change charging policy.

## Fixed design

Use A's ordered sites P02, P08, P16 in all four cells:

| Cell | Ports | Vehicle homes |
|---|---|---|
| A | 1/2/3 | 4/4/4 |
| A_balanced | 2/2/2 | 4/4/4 |
| A_proportional | 1/2/3 | 2/4/6 |
| A_balanced_unequal_fleet | 2/2/2 | 2/4/6 |

Total ports=6 and total vehicles=12 always. Group vehicle IDs in depot order exactly as the original runner does; for 2/4/6, IDs 1–2, 3–6, 7–12 respectively. FIFO's vehicle-ID tie breaker is preserved; the deterministic ordering is part of the explicit intervention, not averaged over random vehicle identities. Home placement may affect both spatial availability and charging competition. Do not interpret the contrast as isolating queueing alone. The fourth cell is essential: selecting only three cells would not identify the interaction. Other port permutations, fleet distributions, sites, networks and operating points are outside the estimand.

Use original E0 energy constants, unchanged simulator SHA256, graph, hotspot scenarios, dispatch policies and reserve, FIFO, return-to-station and taper logic. All initial SOCs 25%, 150 requests over 1800 s, max simulation 14400 s. Three spatial scenarios nominal/academic/hostel, two policies greedy/hungarian. All weights equal and each seed runs all 24 cells × scenario × policy combinations. No changes to underlying simulator; new controller calls existing explicit home allocation API and adapts only the archive validator's fixed four-home count assertion. Ordered metadata and actual per-vehicle home records are independently checked, as are ports and source hashes.

## Seeds, budget and gates

128 fresh seeds from SHA256 namespace UGV-STUDY2-W2-PLACEMENT-FACTORIAL-V1 (VALIDATION, zero-based index, see placement.py), disjoint from prior reserved original, selection, sensitivity, stress and W1 seeds. Collision halts, no redraw. Number fixed prospectively as a compute-budget choice matching the stress study's seed count. No guaranteed interaction power: its SD is unknown. For primary unadjusted 95% interval, nominal half-width is about 0.175 times the observed paired-interaction SD (not a promised precision). For example, SD 2 unserved per 100 gives about ±0.35. No post-hoc sample expansion.

12 historical E0 replays (both old 4/4/4 cells × three scenarios × two dispatch policies, stress index 0). Use the independently approved W1 protocol's historical references, verified against original stress receipts and archives. Replays excluded from inference. Then run exactly 24 jobs (first fresh seed), inspect configuration/integrity and storage only, no comparative outcomes. Then 3048 remaining jobs after gate. Total 3084 including replays. 3,072 fresh jobs = 128 × 4 × 3 × 2. At about 23 s/job (W1 first-block rough timing), approximately 20 hours, subject to actual VM throughput. No other campaign simultaneously. Preparation and VM unit tests are allowed during W1, but execution is prohibited until W1 complete and prior locks available. W1 completion receipt, count and approved protocol hash required. Hold all frozen prior locks and newly discovered campaign locks through each batch. Reserve 5 GiB; first-block actual size with 25% buffer must fit remaining runs. Stop/audit any orphan, mismatch or interruption, never delete or skip evidence.

## Analysis

For seed i and cell C, Y_i(C) is unserved requests per 100 averaged equally across both algorithms and three scenarios. Each run contributes 100×unserved/150. Seeds, not individual runs, are independent units. Define d_equal = Y(A_balanced)−Y(A), d_unequal = Y(A_balanced_unequal_fleet)−Y(A_proportional). Negative port effect favors balanced ports. Primary interaction I=d_unequal−d_equal, a two-sided paired-t 95% interval at seed level and fixed n=128. Positive I means the balanced-vs-unequal contrast moves upward under 2/4/6 (attenuation only if d_equal is negative; inspect both actual estimates); negative I means it moves downward. If interval excludes zero, evidence of interaction in this operating point; otherwise inconclusive, not equality. No claim of practical equivalence or generic benefit.

Service secondary family of 4 simultaneous Bonferroni paired-t intervals: d_equal, d_unequal, placement effect at unequal ports = Y(A_proportional)−Y(A), placement effect at balanced ports = Y(A_balanced_unequal_fleet)−Y(A_balanced). Operational family of 6 intervals: the two port contrasts and interaction for each of queued vehicle-seconds per 100 requests and shutdown fleet-time percentage. Within-family alpha=.05; three separate inference families, no study-wide joint 95% claim. Total 11 intervals. Report every interval, sign and absolute cell means whatever the result. No pooled-run tests. Descriptive 10,000 paired bootstrap resamples and sign counts (zero tolerance 1e−12) for service contrasts; no additional formal decisions. Operational secondary outcomes and site queues/home-cohort completed totals descriptive, not causal mediation; home counts differ and total cohort completions are not per-vehicle rates. Site-level results labelled based on initial home assignment, not actual service or charging location. No cherry-picking.

## Limits

Single campus, one site set, one fleet size, one stressed condition, unchanged E0 uncalibrated battery assumptions and original charging policy. Placement changes starting spatial availability as well as competition; deterministic ordered IDs are retained and the result is not an ID-order sensitivity study. W1 is the separately frozen energy sensitivity. W3–W5 require independent design and review and cannot be inferred from W2. W2 remains informative if the primary contrast is null or reverses the prior effect.
