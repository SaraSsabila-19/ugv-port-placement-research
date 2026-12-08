# Simulation model

The simulator is the archived application `app.py`, one copy per demand scenario folder (for W2: `archive/C2_reproducibility_v1/campaigns/W2/{nominal,academic,hostel}/app.py`, plus `archived_app.py`). Each copy is fingerprinted in the protocol and the verifier checks those hashes. Depot selection lives in `flexible_depot_policy.py` and port queuing in `charging_port_allocator.py`. W3 adds `policy_app.py` and its own allocator. W4 uses the guarded production code under `archive/R18_20_W4_Confirmatory_Candidate_v1/`.

Nothing in this repository runs the simulator. The settings below are what the frozen code and the last frozen parameter table (`archive/packages/R25B_Final_Followup_v1/tables/Table01_parameters.csv`) record.

## Fleet, depots and demand

| Setting | Value | Status |
|---|---|---|
| Vehicles | 12 | Fixed design (W2, W4) |
| Charging ports / depots | 6 / 3 | Fixed budget |
| Fleet placements | 4/4/4; 2/4/6 | Low / mid / high depot roles |
| Port allocations | 1/2/3; 2/2/2 | Fixed vectors |
| Demand | 150 requests in 1,800 s | Proxy scenarios; W1 also 100 |
| Pickup deadline | 480 s | Maximum wait |
| Episode cap | 14,400 s | Runs also end at completion or settling |
| Dispatch | Greedy; Hungarian | Equal energy and time weights |
| Dispatch window / urgent slack | 30 s / 60 s | Frozen runtime |
| Active-request cap | 6 | Frozen runtime |
| Ride time limit | 2 × direct travel time + 300 s | Frozen runtime |
| Boarding / alighting dwell | 10 s / 5 s | Model assumption / frozen runtime |

## Vehicle and energy

| Setting | Value | Status |
|---|---|---|
| Battery capacity | 9,000 Wh (60 V, 150 Ah) | Model assumption |
| Initial charge / reserve | 25% / 20% (450 Wh above reserve at start) | Fixed |
| Speed cap / motion step | 22 km/h / 0.30 s | Model assumption |
| Empty / passenger mass | 825 kg / 80 kg | Model assumption |
| Acceleration / braking cap | 0.8 / 1.5 m/s² | Model assumption |
| Motor torque / power | 55 Nm / 4 kW | Model assumption |
| Gear ratio / efficiency, wheel radius, mass factor | 12.49 / 0.95, 0.2675 m, 1.20 | Model assumption |
| Charger / battery charge efficiency | 0.90 / 0.85 | Model assumption |
| Charge taper onset / end fraction | 0.80 SOC / 0.10 | Model assumption |
| Low-energy restart margin | 50 Wh | Model assumption |
| Charge request / release threshold | 80% / 95% SOC | Frozen runtime; under E0 the 80% threshold is not reached within the episode cap |

Energy models (W1 varies them; W2, W3 and W4 use E0):

| Model | Travel and dwell auxiliary | Charger DC bus |
|---|---|---|
| E0 | 50 W | 1,500 W |
| E1 | 292.8 W | 1,500 W |
| E2 | 50 W | 1,130 W |
| E3 | 292.8 W | 1,130 W |

Parked auxiliary load is 50 W in all four. The 292.8 W figure adds 242.8 W, taken as an analogue from Brown et al. (2022, Sensors 22:5999, https://doi.org/10.3390/s22165999), to the 50 W base. The 1,130 W bus is a lower-bound analogue from a lead-acid golf-cart battery brochure (Rentech 4-EVF-150). Both are analogues, not measurements of the modelled vehicle. Source reasoning: `archive/C2_reproducibility_v1/campaigns/W1/SOURCE_DECISION.md` and `archive/packages/R21_Provenance_Review_v1/PROVENANCE.md`.

## Networks

| Network | Graph file | Routing | Notes |
|---|---|---|---|
| UTP | `utp_graph.graphml` (474 nodes, 1,237 directed edges as saved; SHA-256 ebd138a8…) | Converted to undirected at load (`app.py`, `ox.convert.to_undirected`) | Hotspot file: 87 rows, 73 positive-weight nodes, total weight 173. Lineage incomplete. |
| UM | `UM_road_graph.graphml` (331 nodes, 717 edges; SHA-256 9c225ac5…) | Directed | OSM-derived, ODbL 1.0. Hotspots remapped in R18.8 to R18.20; use the scenario CSVs under `archive/R18_20_W4_Confirmatory_Candidate_v1/preflight/baseline/candidate_inputs/`. |

The copies in `archive/R23_Publication_Assets_v1/sources/` (`UTP.graphml`, `UM.graphml`) are byte-identical to the runtime graphs; `verify_repository.py` checks this. The original UM acquisition archive, `archive/C2_reproducibility_v1/supporting/UGV_W4_Network_Inputs_v1.zip` (recovered 8 December 2026), holds the boundary response, cached Overpass responses, the full and retained road graphs, the extracted features, the depot registry and the derived hotspot files. Its graph and registry match the hashes that every W4 profile records.

Because the networks differ in routing, site choice and load, a UTP-versus-UM comparison is a transportability check, not an isolated effect of geography.

## Line references

Constants in the W2 nominal copy of `app.py`: battery and charger settings around lines 440–475, `DT_S` line 879, `DISPATCH_WINDOW_S` line 884, `DISPATCH_URGENT_SLACK_S` line 946, `ARRIVAL_WINDOW_S` and `MAX_WAIT_S` lines 963–964, charge thresholds lines 1453–1454, dwell and ride limits lines 5758–5763, `run_headless` line 11101. The other scenario copies are separate files with their own fingerprints.
