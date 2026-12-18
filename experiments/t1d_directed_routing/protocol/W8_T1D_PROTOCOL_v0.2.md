# W8-T1D protocol, version 0.2: matched directed-versus-undirected routing on the UTP network

Status: design approved for implementation on 12 December 2026, subject to the corrections in this version. Not frozen. No pilot, replay or production simulation is authorised by this document. Freezing needs a separate approval of this version (section 13).

Supersedes version 0.1 (`superseded_v01/W8_T1D_PROTOCOL_v01.md`). Changes are listed in section 14.

Frozen inputs: engine `backend_source.py` / `app.py` (SHA-256 86b01604…), UTP graph (ebd138a8…), UTP hotspot files nominal (6a55a275…), academic (dfbc5a38…), hostel (4c680cae…), `flexible_depot_policy.py` (8bad5d8a…), `charging_port_allocator.py` (e8e9ed92…), W5 endpoint table, campaign summary and 7,248 receipts. All match the fingerprints in the W5 Experiment 1 UTP receipts. None is modified.

## 1. Question and scope

Unchanged from 0.1. All 164 UTP node pairs without a reverse arc are tagged one-way in OpenStreetMap, and the undirected UTP model drives against them over 6.82% of reconstructed distance. The experiment asks whether the UTP fleet–port mismatch penalty stays positive when the engine respects those directions, and how much the routing rule changes it on identical workloads. It does not establish legal road status, does not touch UM and does not revisit energy.

## 2. Design

UTP only; 2 routing conditions (undirected, directed) × 4 mismatch cells ((F+,P−), (F+,P+), (F−,P+), (F−,P−)) × 3 scenarios × 2 algorithms × 32 seeds = 1,536 episodes. Everything else as in Experiment 1: depot roles P02, P08, P16; 12 vehicles; six ports; 150 requests over 30 min; 25% initial SOC; E0; baseline station selector; 14,400-s simulation limit.

Registry `T1D_job_registry_DRAFT.csv` (63ca2243…): 1,536 confirmatory jobs, 48 pilot jobs. Seeds `T1D_seeds_DRAFT.csv` (6ba477d2…), derived as SHA-256 of `W8-T1D|UTP|main|i`, first 8 bytes, shifted right one bit; pilot `W8-T1D|UTP|pilot|0`.

## 3. Estimands and analysis

Estimands, family, intervals and practical reference are unchanged from 0.1: θ_D (directed mismatch penalty) and Δ = E[A_D(k) − A_U(k)], two-sided 97.5% paired-t intervals, df = 31, δ = 0.5 pp.

Degenerate estimands. If the seed-level SD of a primary estimand is at most 10⁻¹² pp, it is classified DEGENERATE_CONSTANT_CONTRAST. The constant value is reported, no interval is formed, and no equivalence, null or precision statement is made. This replaces the 0.1 behaviour, in which a constant zero interaction would have been labelled "no material change".

Analysis code `t1d_analysis.py` version 0.2 (SHA-256 in `SHA256SUMS.txt`). Inputs: endpoint table, registry, frozen workload manifest, release record (engine and graph fingerprints), and the execution receipts. It stops without output on any of the following:
- registry: wrong size; duplicated job ID; duplicated or missing factorial configuration; a seed index mapped to more than one seed; workload groups that are not 96 groups of 16 jobs with one seed and one scenario each;
- counts: a missing value; any value that is not a non-negative integer written as digits (so "34.5", "34.0", "−1", "NA" and blanks are rejected); unserved above requests; requests other than 150;
- fingerprints: a missing or malformed SHA-256 (not 64 lowercase hexadecimal characters) for workload, engine, graph or receipt;
- binding: a job whose workload hash differs from the frozen manifest entry of its own workload group; a manifest that does not cover exactly the registered groups; two workloads in the manifest (any phase) with one fingerprint;
- receipts: a missing receipt; a receipt file whose SHA-256 differs from the endpoint row; any receipt field (job ID, seed, routing, cell, scenario, algorithm, requests, unserved count, workload hash, engine hash, graph hash) that differs from the endpoint row or the registry; an archive not marked validated; engine or graph fingerprints different from the release.

Regression tests `test_t1d_analysis.py`: 34 tests, all pass (`regression_tests/REGRESSION_RESULTS.json`). They include the three controls reported by the external check (missing unserved count, fractional unserved count, missing workload fingerprint), every rejection rule above, the substitution of a pilot workload hash into a production job, and six valid data sets with known classifications, two of them degenerate.

## 4. Workloads: generated and frozen once

1. Workloads are generated once, before the pilot, with the frozen engine's own generator functions (`prepare_canonical_trial`, `generate_trial_demand`, `generate_trial_arrival_schedule`, `derive_trial_seed`) on the frozen undirected graph and the scenario hotspot files, and written exactly as the engine writes `canonical_requests.csv`.
2. Generator check: the same code reproduced all 96 archived W5 Experiment 1 UTP workloads (32 seeds × 3 scenarios) byte for byte from their trial seeds (`workloads_frozen/workload_freeze_report.json`).
3. Frozen manifest `workloads_frozen/workload_manifest.csv` (67c654cd…): 96 confirmatory and 3 pilot workloads, each with its SHA-256 and file, each bound to exactly 16 registered jobs. No fingerprint repeats, and none equals an archived W5 workload.
4. At run time the controller supplies the bound file as the expected workload, as W5 did with `canonical_expected.csv`, for both routing arms. The engine also regenerates the workload on the undirected graph from the seed; the regenerated file must equal the bound file byte for byte, or the job fails.
5. Production jobs are checked against the manifest entry of their own workload group. The pilot workloads are checked against their own entries and are never used as a reference for production.
6. Because the generator's routability check only sees the undirected graph, the directed graph can never cause a pair to be redrawn.
7. The authors' machine must regenerate the manifest with `t1d_freeze_workloads.py` before freezing; it must reproduce 67c654cd… exactly. A mismatch stops the work.

## 5. Routing semantics in the directed arm

Engine `backend_source_t1d.py` (4d8278a9…), built from the frozen engine by `make_t1d_engine.py` with four exact-match replacements (diff `t1d_engine.diff`, 920518aa…). In undirected mode (the default) the routing graph is the same object as the frozen graph, and no output file, log line or run-setting field is added.

| Quantity | Graph used in the directed arm | Mechanism |
|---|---|---|
| Plan legs, pickup and drop-off insertion | directed | `SharedRideEngine._leg` → `shortest_path` → `ROUTING_G` |
| Direct-trip time for a new request | directed | `_leg(pickup, drop-off)` |
| Ride-time limit (2 × direct time + 300 s) | directed | uses that request's own directed direct time, stored at assignment |
| Terminal return to home depot | directed | `_leg(source, home node)`; no path makes the plan infeasible |
| Charging-station choice and return energy | directed | station legs through `_leg` |
| Executed leg progress, edge lengths and geometry | directed | `safe_edge_data` returns only u→v arcs |
| Direct-depot accessibility diagnostic | directed | `summarize_direct_depot_accessibility` on `ROUTING_G` |
| Depot catalogue, snapping, demand generation, node coordinates | frozen undirected | unchanged, so catalogue and workloads are identical across arms |

Cache isolation: the path-cache key carries the routing mode, and the cache is tied to the identity of `ROUTING_G`. The routing mode is read once per process from `V2_ROUTING_MODE` and the routing graph cannot be reconfigured. Each job runs in its own process, as in W5, so the per-engine leg cache cannot carry entries across modes.

Missing paths: in the directed arm a missing path is recorded with source, target and simulation time, the candidate becomes infeasible, and a missing path between two nodes of the main strongly connected component raises an integrity failure. The routing fingerprint and events are written to the controller receipt (`routing_record()`).

Controller dependency: the guarded frozen engine blocks execution inside `prepare_run_output_files` and the headless runner; the W5 controller unblocks it. That controller is not in this package. The T1D controller must be the W5 controller with only two changes: it sets `V2_ROUTING_MODE`, and it adds `identity.routing`, `identity.routing_record`, `identity.engine_sha256` and `identity.graph_sha256` to the receipt. B1 and B2 test this.

## 6. Offline checks completed (12 December; no simulation)

All on the frozen inputs, using the patched engine's own routing functions loaded by AST extraction (`t1d_network_checks.py`; results `network_checks/T1D_network_checks.json`).

| Gate | Result |
|---|---|
| G1 graph identity | Pass. 474 nodes, 1,237 arcs; 164 ordered pairs without reverse, all tagged one-way; the directed routing graph has the same nodes and coordinates; in undirected mode the routing graph is the module graph. |
| G2 directed connectivity | Pass. Components of 472, 1 and 1 nodes; the two single nodes (5257275330, 5257275331) are one-way stubs. All 74 listed hotspot nodes (73 with positive weight), the three depot nodes (P02 6182889058, P08 6182889469, P16 6273985132; snap 29, 30 and 18 m) and all 73 archived leg endpoints are in the main component. |
| G3 depot accessibility (diagnostic) | 219 depot–hotspot pairs, none unreachable. Median extra outbound distance 75 m; 29 pairs gain more than 300 m. Largest: P08 to the hotspot at node 6182889454 rises from 73 m to 912 m. Pickup-time feasibility is read from run outputs. |
| G4 routing feasibility | Pass. All 13,856 archived UTP route rows (983,851 legs) have a directed path; directed lengths equal an independent Dijkstra within 1.4 × 10⁻¹² m; wrong-way distance on directed paths is 0; extra distance 43,245.67 km, as in Stage 7. The patched engine in undirected mode reproduces every archived leg distance within 4.5 × 10⁻¹³ m. |
| Reachability of frozen workloads | Pass. All 14,850 requests in the 99 frozen workloads are class R0 under directed routing (pickup reachable from every active depot, drop-off from pickup, depot from drop-off). |
| B4 router fixtures | Pass. On a five-node fixture the directed router takes the 16-m legal detour and the undirected router the 10-m one-way arc; an unreachable stub gives an empty route and one recorded event; the guard raises for two main-component nodes; cache keys carry the mode. |
| B6 static scan | Pass. Routing calls on the undirected module graph occur only in demand generation and the depot catalogue; all plan and diagnostic routing uses `ROUTING_G`. |

## 7. Seed collision checks (completed for every registry available)

`t1d_seed_check.py` collected 1,714 distinct seed values from 14,602 files: the historical seed registry (W1, W2, W3 and stress trial and replay seeds), the W4 confirmatory and pilot releases, all W5 receipts, run summaries, release and design files, and the engine's default trial-seed list. Results (`T1D_seed_check_result.json`):
- the 33 new trial seeds are distinct and appear nowhere in the collected values;
- the 132 engine stream seeds they produce (demand, arrival, algorithm, initial SOC; 128-bit SeedSequence derivation) are distinct, do not equal any stream seed derived from any collected seed, and do not equal any collected value;
- the reimplemented derivation reproduces all 28,992 stream seeds recorded in the 7,248 W5 run summaries.

Not covered, because the lists are not available here: the eight W5A pilot seeds; W5 technical-qualification seeds other than the two in the release; the earlier seed lists that the W1 to W3 protocols checked against (659, 724 and 852 seeds). The authors run the same script on those lists before freezing. Any collision stops the work.

The engine draws randomness only from the four seeded streams (the global `random` and `numpy.random` states are seeded once at import and not used in simulation code), so trial-seed and stream-seed distinctness covers the effective random states.

## 8. Unsettled requests and the simulation time limit

Version 0.1 both required every request to settle and allowed an endpoint to be taken at the limit. That is resolved as follows. The frozen engine writes terminal request records and the run summary only after all requests and vehicles have settled, so a job stopped by the 14,400-s limit has no valid endpoint. Such a job is therefore an integrity failure, never an endpoint:
- in the pilot, it stops the work; the limit can only be changed by a dated amendment applied to every job before production;
- in production, scheduling halts and no analysis is run. The only permitted continuation is a dated, approved amendment that reruns the whole production release under the new limit. The failed release is kept on record. No job is substituted, excluded or rerun on its own.

Margin: the longest of the 768 archived UTP mismatch-cell episodes lasted 3,061.5 s of simulated time (all W5: 3,628.2 s), so the limit is 4.7 times the longest comparable episode. Directed legs are about 11% longer.

## 9. Backward compatibility and replay

Tests as in 0.1 (B1 replay of the 24 archived jobs in `T1D_replay_set_DRAFT.csv`, B2 frozen versus patched engine on the 24 undirected pilot jobs, B3 workload identity, B5 direction audit), now with the permitted differences fixed before testing in `T1D_replay_volatile_allowlist.json`:
- wall-clock columns only: timing and dispatch-latency columns, dispatch runtime summaries and budget-miss counts in `run_summary.csv`, `runtime_ms` in RUNTIME rows of `fleet_log.csv`, `wall_time_s` and `results_dir` in `headless_status.json`;
- engine source files and source-fingerprint fields, which must equal the patched engine;
- controller files, compared on identity fields only;
- no new output files.

Everything else must be byte- or value-identical, with equal row counts and order. Every listed column must exist in the archived files; a missing name is an error. No dispatch decision in the frozen engine reads a wall-clock value (`DISPATCH_BUDGET_MS` is only measured and reported), so this list cannot hide a behavioural difference.

## 10. Pilot, runtime, storage, execution

Pilot: 48 jobs on the pilot seed, both arms, all 24 strata, technical checks only, excluded from inference, endpoints not summarised by arm.

Runtime, from the archived receipts: the 768 W5 UTP mismatch-cell jobs used 3.6 CPU-hours in total (mean 16.9 s, 95th percentile 22.3 s, maximum 35.2 s per job; peak memory 383 MiB). Projected for 1,536 jobs with 11% longer directed legs: about 8 CPU-hours, under two hours on five workers. Stop before production if the pilot projects more than 24 CPU-hours or any pilot job exceeds 180 s. The per-job wall-clock timeout stays at the W5 value of 900 s.

Storage: these archived jobs averaged 418.6 KB (maximum 428.8 KB), so 1,536 jobs need about 0.64 GB. Require at least 10 GB free at launch; halt below 5 GB (the W5 release reserve was 5.4 GB).

Execution safeguards as in 0.1: one release; five workers, one numerical thread each, one process per job; fixed random job order interleaving the arms; no automatic retries; failed attempts kept; halt on integrity failure; no interim looks; endpoints extracted only after all 1,536 jobs complete and both validators pass.

## 11. Interpretation rules

Unchanged from 0.1, with one addition: a DEGENERATE_CONSTANT_CONTRAST result for θ_D or Δ is reported as a constant observed value under the tested conditions. It is not read as positive, null, equivalent or reversed, and the manuscript says only that the contrast took the same value in every seed.

## 12. Accounting and reproducibility

Accounting unchanged: 29,664 preserved simulations; W8-T1D 1,536 confirmatory and 48 pilot jobs recorded separately; replays and fixtures outside both totals. Reproducibility and independent recomputation as in 0.1, plus the frozen workload manifest, the engine patch and its builder, the allowlist, the seed-check output and the network-check output.

## 13. Approvals needed

1. Approval of this version 0.2 for freezing, with any amendments.
2. Authors' machine: regenerate the workload manifest (must equal 67c654cd…) and run the seed check on the W5A pilot, technical-qualification and pre-W1 seed lists.
3. Authors' machine: rerun `t1d_network_checks.py` with the production environment and confirm the same results.
4. Approval to run B1, B2, B3 and the 48-job pilot.
5. After the pilot report, separate approval of the 1,536-job production release.

## 14. Changes from version 0.1

1. Analysis rejects invalid counts, missing or malformed fingerprints, duplicate factorial configurations and receipt mismatches; 34 regression tests added.
2. DEGENERATE_CONSTANT_CONTRAST classification for zero-variance estimands.
3. Workloads generated and frozen once, bound to 16 jobs each, generator validated against 96 archived workloads.
4. Production workload hashes checked against their own manifest entries, not the pilot.
5. Routing semantics for direct-trip times, ride limits, terminal return, charging legs and cache isolation specified and implemented.
6. Seed and effective RNG stream collision checks run against every registry available, with the remaining gaps named.
7. Unsettled requests at the time limit treated as an integrity failure in both pilot and production.
8. Permitted replay differences fixed before testing.
9. Runtime and storage figures taken from the archived receipts in place of the roadmap estimate.
