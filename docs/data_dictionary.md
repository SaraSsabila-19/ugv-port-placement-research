# Data dictionary

Codes used throughout: fleets `F0` (4,4,4), `Fplus` (2,4,6), `Fminus` (6,4,2); ports `P0` (2,2,2), `Pplus` (1,2,3), `Pminus` (3,2,1); scenarios `nominal`, `academic`, `hostel`; algorithms `greedy`, `hungarian`; selectors (policies) `baseline_time`, `queue_pressure_draft` (the queue-pressure selector; the frozen code keeps the name). SOC is the initial state of charge as a fraction (W5) or in thousandths (`soc_milli`, W9). `seed` is the 64-bit workload seed: the independent unit.

## Endpoints

| File | Rows | Key columns |
|---|---|---|
| `data/w5/endpoint_table.json` | 7,248 (Experiments 1–3) | list of records: `job` (stage `W5B`/`W5CD`/`W5E`, network, scenario, algorithm, policy, requests, soc, fleet_id, port_id, seed, seed_index), `unserved_requests`, `completed_requests`, `canonical_sha256` (hash of the run's canonical output), `archive_validated`, `synthetic` |
| `data/t1d/endpoints.csv` | 1,536 | job_id, seed, routing (`directed`/`undirected`), fleet_id, port_id, scenario, algorithm, requests, unserved_requests, canonical_sha256, engine_sha256, graph_sha256, receipt_sha256 (SHA-256 of `data/t1d/receipts/<job_id>.json`) |
| `data/w9/endpoints.csv` | 6,720 (Experiments 4–5) | stage (`CONF-A`/`CONF-C`), network, model (`E0` nominal, `ESOGU` effective), soc_milli, fleet, ports, total_ports, allocation, routing, scenario, algorithm, seed, unserved, withdrawn_Wh, charged_Wh, grid_Wh, distance_km, shutdown_events, canonical_sha256 |
| `data/w4/w4_job_endpoints.csv` | 3,072 (historical W4 export, kept as provenance; the W4 computational reproduction, the designated auditable W4 dataset, reproduced every record exactly in job identity, completed and unserved counts and canonical workload hash; the `receipt_sha256` column refers to the unavailable original receipts and was not reproduced) | job_id, seed_index, seed, scenario, cell (`A`, `A_balanced`, `A_proportional`, `A_balanced_unequal_fleet`), algorithm, completed_requests, unserved_requests, canonical_sha256, receipt_sha256 |

W4 cells: `A` even fleet with concentrated ports, `A_balanced` even fleet with even ports, `A_proportional` uneven fleet with matching concentrated ports, `A_balanced_unequal_fleet` uneven fleet with even ports.

## Receipts

`data/t1d/receipts/<job_id>.json`: one per T1D run. `job` (design cell), `run_identity`, `file_manifest` (SHA-256 of every engine, module, input and output file of the run), `core` (canonical_sha256, completed_requests, unserved_requests, minimum_soc_Wh, duration_s, max_leg_energy_error_Wh), `archive_sha256`, `archive_validated`, `direction_audit`. W5 and W9 receipts have the same structure and are held externally (`docs/external_data.md`).

## Diagnostics

| File | Content |
|---|---|
| `data/w5/W5_MECHANISM_PER_RUN.csv` | per W5 run: loss_pp, waiting, grid and battery energy, shutdowns, load shedding, expiries, charging queue, grants, peak queue (operational diagnostics, Section 8 of the article) |
| `data/w5/W5_MECHANISM_PER_STATION.csv`, `..._DESCRIPTIVE_CONTRASTS.csv` | per-station diagnostics and their descriptive contrasts |
| `data/w5/extracted_legs/` | legs and vehicle episodes extracted from the W5 run archives for the energy screens: leg types (distance, inferred mass), vehicle episodes, leg counts, route frequencies, parameter bindings |
| `data/historical/historical_execution_seed_ledger.csv` | 31,296 accepted historical executions (W1–W5, Stress, T1D): campaign, execution_id, trial_seed, receipt_sha256, acceptance_index_sha256, evidence_level, original_path |
| `data/historical/historical_replays.csv` | historical episodes replayed in technical qualification |
| `data/external_derived/` | per-trip external energy values (from ESOGU-ML5EV), half-hourly demand counts (from RealLabHH emoin), allocation summaries, energy-file screening |

The `original_path` column and several frozen records contain absolute paths of the machines that produced them, including the author's user name. They are kept so that the recorded hashes stay valid.
