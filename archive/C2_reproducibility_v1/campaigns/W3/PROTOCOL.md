# W3 candidate protocol: charging admission policy × port allocation

Status: candidate; independent review of the materialized VM protocol hash, code and tests mandatory. W3 is a separate sensitivity extension, not a change to the original selection, stress factorial, W1 or W2. No W1/W2 extension outcomes were opened while drafting. No simulation before both W1 and W2 complete.

## Scientific question

Does the fixed-layout service effect of balancing the six charging ports depend on the assumed charging queue admission rule? FIFO was used throughout the original study, under which the earliest waiting request receives a free port. Under a hard battery reserve, allocating a free port to the most depleted eligible vehicle could affect service and shutdown exposure, but could also delay vehicles nearer service readiness or starve higher-SOC waiters. This is a controlled policy sensitivity, not a proposal that the alternative is universally optimal. Test the interaction rather than selecting a better policy using these validation seeds.

## Design and intervention

At A's ordered sites P02, P08 and P16, 12 vehicles with fixed initial homes 4/4/4, 25% initial SOC, 150 requests in 1800 s, same E0 energy model (50 W original loads; original charging power/taper), same reserve and same request-generation, routing, greedy/Hungarian dispatch and eligible charging criteria. Max simulation 14400 s. Three frozen spatial demand scenarios nominal, academic and hostel. All configurations use exactly six ports. Four cells:

| Cell | Ports | Non-preemptive port admission |
|---|---|---|
| A | 1/2/3 | FIFO |
| A_balanced | 2/2/2 | FIFO |
| A_soc | 1/2/3 | Lowest current SOC, then FIFO |
| A_balanced_soc | 2/2/2 | Lowest current SOC, then FIFO |

The FIFO sort key is (first request arrival tick time, vehicle ID). The alternative is (current stored battery Wh, first request arrival tick time, vehicle ID). Every vehicle has identical capacity so Wh ranking is identical to SOC fraction ranking. No epsilon buckets or future information. Snapshot is taken after the original dispatch decision and before any vehicle advance on the same tick. Only currently eligible, stationary contenders for the station can compete. Existing charging occupants requesting their port retain it until departure, eligibility cancellation, station change or the original stop threshold; no preemption, forced interruption, extra charge power or altered hysteresis. Waiting requests lose queue priority on cancellation or station change, as in FIFO. No queue-aware return selection, station reassignment, or change to any dispatch objective. A waiting vehicle can be deprioritized repeatedly; no fairness guarantee. All four cells share one instrumented W3 simulator version. Only policy parameter changes across the two admission policies.

## Implementation and trace integrity

Original `archived_app.py` and `original_allocator.py` are included as immutable references. `policy_app.py` is a separate W3 simulator copy, limited differences: explicit queue policy constant/settings; allocator constructor receives policy; active-run guard; actual SOC snapshot alongside the existing charging eligibility snapshot. New `charging_port_allocator.py` preserves the original release/retention, queue arrival and statistic logic; validates snapshot before mutation; changes admission sort key and adds audit records. The report logs policy ID and each station grant event (time, free ports, retained IDs, current SOC and queue time of candidates, selected IDs). Independently validate sorted priority, capacity, unique candidate IDs, grant totals, admitted wait sums, settings configuration hash, allocator file hash and archived W3 backend hash, each receipt. Audit evidence records candidate values provided by the live simulator; it does not independently measure physical batteries. Tests exercise original FIFO parity on 2,000 randomized ticks, low-SOC sorting, non-preemption, tie breaks, cancellation and malformed input; actual extracted simulator step demonstrates that snapshot precedes advance. VM tests repeat on imported actual module without demand runs. Full historical replay must pass before fresh runs.

## Seeds and execution

128 fresh deterministic seeds from SHA256 namespace UGV-STUDY2-W3-QUEUE-POLICY-FACTORIAL-V1, VALIDATION, index 0..127; verify against historical original/selection/reserved/sensitivity/W1/W2 seed sources on VM. Collisions halt without redraw. Fixed seed budget comparable to stress and W2, not a guaranteed power claim; approximate primary half-width 0.175 times observed paired interaction SD. 3,072 fresh jobs: 128 × four cells × three scenarios × two dispatch policies. 12 historical replays for FIFO A/A_balanced, both policies and three scenarios at the stress index 0, from independently approved W1 references; verify exact receipt, source and canonical workload. Exclude replays from all inference. Sequence: after W1 and W2 completion and approved W3 hash, 12 replay runs, then first fresh seed (24 jobs), audit integrity/actual policy/placement/remaining disk only, then 3048 remaining runs. No concurrent campaigns; controller holds known and newly discovered locks. 5 GiB reserve and 25% storage buffer based on first block. Stop and preserve all evidence if mismatch, interruption or orphan. No post hoc sample-size adjustment, parameter changes, or selective reporting.

## Statistical analysis

For each independent seed, average unserved requests per 100 equally across the three scenarios and two dispatch policies within each cell. Negative X-minus-Y means fewer unserved for X. Let d_FIFO=Y(A_balanced)−Y(A), d_SOC=Y(A_balanced_soc)−Y(A_soc). Primary interaction I=d_SOC−d_FIFO, unadjusted two-sided paired-t 95% interval, n=128. If CI excludes zero, evidence of a policy×port interaction for this operating point. Otherwise inconclusive, not equivalence. Positive interaction means contrast increases under low-SOC priority (attenuation only if d_FIFO is negative); negative means it decreases. Report both absolute contrasts and levels even if inconclusive.

Secondary service family: 4 Bonferroni paired-t CIs for d_FIFO, d_SOC, A_soc−A and A_balanced_soc−A_balanced. Operational family: 6 Bonferroni CIs for the two port contrasts and interaction for queued vehicle-seconds/100 requests and shutdown fleet-time percentage. All three families are separate (1+4+6=11 intervals); do not claim joint study-wide 95% coverage. Report all absolute cell outcomes, scenario×dispatch means, station queues, home-cohort completion totals, seed means and descriptive signs/10,000 paired bootstrap resamples for service contrasts. No additional significance claims from descriptive diagnostics. Shutdown and queues are not causal mediators by this analysis. Original B−A and selection results remain separate.

## Limitations

One campus, one site set, one fleet distribution, one stressed operating point, E0 uncalibrated energy model, identical battery capacities and one simple alternative policy. W2 separately varies initial vehicle placement; W3 does not establish policy×placement interaction. W1 remains a distinct energy sensitivity. No general optimality, fairness, operational resilience, physical calibration, or field validation claim. Report nulls and reversals as well as favorable outcomes. W4 and W5 will require separate protocols.
