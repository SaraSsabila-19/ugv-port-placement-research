# Study design and statistical methods

This page summarises the design. The frozen protocols in `experiments/` and the article govern where they differ from it.

## Matched seeds

Every experiment uses matched workloads: all treatments of one seed share that seed's demand and arrival streams. The seed is the independent statistical unit; its episodes are matched observations, not independent replicates. Intervals are t intervals over seed-level contrasts, adjusted within each frozen family.

Unserved requests are expressed in percentage points (pp) of generated requests.

## Experiments

| Experiment | Campaign | Question | Design per seed | Seeds | Episodes |
|---|---|---|---|---|---|
| 1 | W5B | Does opposed rather than aligned fleet–port concentration raise unserved requests at 25% SOC? | 3 fleets × 3 port vectors × 3 scenarios × 2 algorithms = 54 | 32 per network | 3,456 |
| 2 | W5CD | Is the fleet × port interaction moderated by SOC (25, 50, 75%) and demand (100, 150, 200 requests)? | 4 cells × 3 demand × 3 SOC × 2 scenarios = 72 | 21 per network | 3,024 |
| 3 | W5E | Does a queue-pressure station selector change the interaction? | 4 cells × 2 selectors × 2 scenarios = 16 | 24 per network | 768 |
| Directed routing | T1D | Does the Experiment 1 mismatch hold under directed routing on UTP, and does routing change it? | 4 cells × 2 routings × 3 scenarios × 2 algorithms = 48 | 32 (UTP) | 1,536 |
| 4 | W9 CONF-A | Where along a fixed SOC grid does the mismatch appear, relative to energy bands fixed by a calibration stage? | 9 (UTP) or 10 (UM) model × SOC points × 12 | 16 per network | 3,648 |
| 5 | W9 CONF-C | What is the smallest opposed port capacity non-inferior to the aligned six-port reference? | 48 | 32 per network | 3,072 |
| | | **Confirmatory total** | | **282 distinct seeds** | **15,504** |

`results/tables/table_sample_accounting.csv` recomputes these counts from the endpoint files.

Not in the inference: the W5A pilot (144 episodes), 96 T1D technical runs and 10 interrupted commits, W9 qualification (128) and calibration (384), the historical campaigns W1–W4 and Stress, and the 3,168 episodes of the W4 computational reproduction.

## Registered contrasts

- **Mismatch A** (Experiment 1, T1D): A = ½[(L(F+,P−) − L(F+,P+)) + (L(F−,P+) − L(F−,P−))], averaged over scenarios and algorithms within seed.
- **Four-cell interaction J** (Experiments 2, 3): J = [L(F+,P0) − L(F+,P+)] − [L(F0,P0) − L(F0,P+)].
- **SOC moderation**: mean over demand levels of J(75%) − J(25%). **Demand moderation**: mean over SOC levels of J(200) − J(100). **Joint**: [J(200,75%) − J(200,25%)] − [J(100,75%) − J(100,25%)].
- **Policy moderation** (Experiment 3): J(queue pressure) − J(baseline).
- **Routing interaction** (T1D): A(directed) − A(undirected), seed by seed.
- Families and adjustments: Experiment 1 and policy moderation, Bonferroni over 2; SOC and demand moderation, over 4; T1D, 97.5% intervals.

## Experiment 4 hypotheses

Calibration fixed a band [L, U] of initial SOC per network and energy model before any confirmatory run. The grid had points g1 = L − 0.025, g2 = L, g3 = (L + U)/2, g4 = U + 0.025, plus a point sD shared by both energy models.

- H-A1: no difference at g4. Reported as exact observed invariance (no seed with any difference, with a Clopper–Pearson bound on the event rate) or ±0.5 pp equivalence. Exact invariance in 16 tested seeds is not population equivalence.
- H-A2: A > 0 at g1, one-sided, Holm over the four network × model conditions.
- H-A3: A(effective) − A(nominal) > 0 at sD, paired by seed, Holm over the two networks.
- H-A4: location of the change, descriptive only. No continuous threshold is identified.
- Constant samples: an SD floor of 0.222 pp gives model-based intervals around exact zeros.

## Experiment 5 certification

For each opposed capacity from 12 ports downward, in a fixed sequence, the capacity is certified non-inferior if the one-sided 98.75% upper bound of D (opposed minus aligned six-port reference) is below 0.5 pp and both orientation guards are below 1.0 pp. The smallest certified capacity is reported. Margin sensitivity at 0.25 and 0.75 pp is descriptive.

## Where each result is

| Result | Frozen output | Table | Code |
|---|---|---|---|
| Experiments 1–3 | `results/w5/primary_analysis.json` | `table_w5_prespecified_effects.csv` | `analysis/w5/w5_confirmatory_analysis.py` |
| Directed routing | `results/t1d/T1D_FROZEN_ANALYSIS.json` | `table_t1d_directed_routing.csv` | `analysis/t1d/` |
| Experiment 4 | `results/w9/A.json` | `table_w9_energy_band_grid.csv`, `table_w9_hypotheses.csv` | `analysis/w9/w9_analysis.py` |
| Experiment 5 | `results/w9/C.json` | `table_w9_port_non_inferiority.csv` | `analysis/w9/w9_analysis.py` |
| W4 reproduction | `results/w4/` | `table_w4_reproduction.csv` | `analysis/w4/` |
| Energy screens, external context | `results/energy_screens/`, `results/external/` | | `analysis/energy_screens/`, `analysis/external/` |
| Figures | `results/figures/` | | `analysis/w5/build_results.py` (Figures 1, 3, 5), `analysis/figures/make_F6_energy_band_ports.py` (Figure 6) |
