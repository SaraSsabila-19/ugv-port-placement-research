# Data dictionary

## Identifiers used everywhere

| Field | Meaning |
|---|---|
| `cell` | Factorial cell: `A`, `A_balanced`, `A_proportional`, `A_balanced_unequal_fleet` (W2, W4); W1, W3 and Stress add others (see `campaigns.md`) |
| `scenario` | Demand scenario: `nominal`, `academic`, `hostel` |
| `algorithm` | Dispatcher: `greedy` or `hungarian` |
| `seed_index` | Seed block index, 0–127 (0–63 in W1) |
| `seed` / `trial_seed` | 64-bit workload seed for that block |
| `phase` | `extension` (fresh inferential run), `replay` (historical check, excluded), `confirmatory` or `pilot` (W4) |
| `canonical_sha256` | Hash of the canonical request file; identical across matched runs |
| `receipt_sha256` | Hash of the run receipt, as listed in the completion record |

## Run receipts (W1, W2, W3, Stress)

`archive/C2_reproducibility_v1/campaigns/<campaign>/receipts.zip`, one JSON per job named `NNNN.json` by job number. Top-level keys: `job_number`, `job` (the protocol job entry), `protocol_sha256`, `record`, `model_metadata`, `placement_metadata`, `archive_checksums`. Fields of `record` used here:

| Field | Unit | Meaning |
|---|---|---|
| `requests`, `completed_requests`, `unserved_requests` | count | Requests released, completed and not completed; completed + unserved = requests |
| `unserved_per_100` | per 100 requests | 100 × unserved / requests |
| `duration_s` | s | Episode length |
| `waiting_s` | s | Passenger wait (mean, judging by values) * |
| `queue_vehicle_s_per_100_requests` | vehicle-seconds per 100 requests | Time vehicles spent queued for a port |
| `<site>_queue_vehicle_s_per_100_requests`, `<site>_home_cohort_completed` | as above; count | Per-depot queue time and completions by vehicles based there |
| `shutdown_vehicle_s` | vehicle-seconds | Time vehicles spent shut down for low energy |
| `shutdown_fleet_time_percent` | % of fleet time | Shutdown time as a share of total vehicle time |
| `terminal_shutdown_percent` | % of vehicles | Vehicles shut down at episode end |
| `shutdown_events`, `recovery_events` | count | Shutdowns and restarts |
| `total_distance_km`, `productive_distance_km` | km | Fleet distance, and the productive part * |
| `total_energy_consumed_Wh`, `total_energy_charged_Wh`, `total_grid_import_Wh` | Wh | Energy flows |
| `minimum_fleet_SOC_Wh` | Wh | Lowest fleet state of charge |
| `positive_charge_sessions`, `positive_charge_sessions_endpoint_above_80pct` | count | Charging sessions with energy added, and those ending above 80% SOC * |
| `parked_load_shed_Wh` | Wh | Parked auxiliary load shed * |
| `run_id`, `results_dir` | text | Original run identifier and absolute path on the VM (folder not supplied) |

Meanings marked * are read from field names and values; no written definition was found in the archive. Check the computation in `app.py` before relying on them.

## W4 endpoint export

`archive/packages/R19_Cross_Network_Results_v1/evidence/w4_job_endpoints.csv`, 3,072 rows: `job_id, seed_index, seed, scenario, cell, algorithm, completed_requests, unserved_requests, canonical_sha256, receipt_sha256`.

## R22D job-level exports

`archive/packages/R22D_Comparative_Evidence_v1/evidence/`. Produced on the VM; see `MISSING_MATERIALS.md` for what can and cannot be checked.

| File | One row per | Key fields |
|---|---|---|
| `UTP/utp_job_cohorts.csv` | W2 fresh job | completed, unserved, duration_s, `arrival_<0_10/10_20/20_30>min_{requests,unserved}`, direct-feasibility counts |
| `UTP/utp_job_depot_access.csv` | job × depot role | `pickup_within_480s`, `unserved_within_480s` |
| `UTP/utp_static_access.csv` | depot role × pickup node | outbound distance, pickup completion time, `within_480s` |
| `UTP/utp_depot_coverage.csv`, `UTP/utp_arrival_cohorts.csv` | scenario × role; cohort | Aggregates of the above |
| `UM/job_regime.csv` | W4 confirmatory job | as UTP cohorts, plus per-vehicle completions, shutdown, driving and charging time, failure split |
| `UM/job_home_roles.csv` | job × depot role | vehicles, completions, shutdown, driving and charging time, `pickup_within_480s` |
| `UM/static_depot_access.csv`, `UM/depot_access.csv`, `UM/failure_reasons.csv` | as named | Static reach, coverage aggregates, failure reasons |

## Outputs in `results/tables/`

| File | Rows | Columns |
|---|---|---|
| `seed_contrasts.csv` | network × seed block (256) | `equal_fleet`, `unequal_fleet`, `interaction` in unserved per 100 |
| `main_contrasts.csv` | network × contrast (6) | estimate, sd, CI bounds, CI %, per-episode scale, sign counts |
| `cell_means.csv` | network × cell (8) | pooled unserved per 100, counts |
| `strata.csv` | network × scenario × dispatcher (12) | cell means and contrasts |
| `arrival_cohorts.csv` | network × 10-minute arrival cohort (6) | requests, unserved, % unserved, unserved per episode |
| `operating_metrics.csv` | network (2) | completions, % unserved, per-vehicle and per-hour rates, mean duration |
| `depot_coverage.csv` | network × scenario × depot role (18) | nodes within 480 s, weight share, actual share of pickups within 480 s, worst pickup time |
| `robustness_exploratory.csv` | network × contrast (6) | t, bootstrap, sign-flip and Wilcoxon results, from the archived seed contrasts |
| `robustness_exploratory_from_receipts.csv` | network × contrast (6) | the same, from seed contrasts recomputed from receipts (Wilcoxon tie sensitivity check) |
| `shutdown.csv` | campaign × contrast (6) | shutdown share contrasts, percentage points of fleet time |
| `supporting_campaigns.csv` | 12 | W1, W3 and Stress intervals from the frozen analyses |
| `um_static_access_rederived.csv` | depot role × demand node (537) | `role, depot_node, pickup_node, outbound_m, return_m, pickup_completion_s, within_480s`: directed path lengths and the frozen pickup-time estimate from each UM depot role, re-derived from original inputs; byte-identical to R22D `UM/static_depot_access.csv` |

Arrival cohorts are 0–10, 10–20 and 20–30 minutes after the start of the release window. "Per fleet hour" divides completions by episode hours for the whole 12-vehicle fleet.
