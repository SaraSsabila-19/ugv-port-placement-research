# Simulator

One discrete-time simulator framework was used throughout the study. Its shared modules never changed; its engine lineage runs Stress/W1/W2 → W3 → engine A, with engines B and C derived from A; its engine (the `app.py` backend that holds vehicles, requests, routing, energy and dispatch) was extended between campaigns. Every version that produced reported data is kept byte for byte, identified by SHA-256, and tied to the experiments it ran. No engine file was edited for this repository.

## Components

| Path | What it is | Used by |
|---|---|---|
| `simulator/framework/charging_port_allocator.py` | Charging-port allocation: finite ports per station, tick-synchronous first-come-first-served, queue | every campaign (identical bytes, SHA-256 `e8e9ed92…`) |
| `simulator/framework/flexible_depot_policy.py` | Depot and charging-station selection rules | every campaign (identical bytes, `8bad5d8a…`) |
| `simulator/engines/engine_A_w4_w5.py` | Engine A | W4 (UM), Experiments 1–3 (W5, both networks), the W4 computational reproduction, the energy screens (`86b01604…`) |
| `simulator/engines/engine_B_t1d.py` | Engine B: engine A with the directed-routing catalogue fix | directed-routing experiment (T1D), UTP (`5e5219df…`) |
| `simulator/engines/engine_C_w9_utp.py`, `engine_C_w9_um.py` | Engine C: engine A with the W9 changes (energy-model parameters, startup, historical validator) | Experiments 4 and 5 (W9) on UTP and UM |
| `simulator/engines/historical/engine_stress_w1_w2_utp.py` | Earliest engine | historical campaigns Stress, W1 and W2 (`2bd9209e…`); also the reference engine against which the W9 qualification replayed historical episodes |
| `simulator/engines/historical/engine_w3_utp.py` | Direct ancestor of engine A | historical campaign W3 (`bb3a5406…`) |
| `simulator/engines/derivation/` | How B and C were made from A: `make_t1d_engine.py` (generates engine B) and the frozen W9 patch files | |
| `simulator/runners/` | Campaign controllers, workers and validators for W4, W5, T1D and W9. W9 also used the T1D direction audit and replay comparison in `simulator/runners/t1d/` | |

The road graphs and demand hotspot files are inputs, kept in `data/networks/`. Each run's receipt records the hash of every engine, module and input file it used, so the version behind each data row can be checked.

## Experiment to version

| Experiment | Engine | Network inputs | Runner | Frozen configuration |
|---|---|---|---|---|
| Experiments 1–3 (W5B, W5CD, W5E) | A | `UTP_road_graph.graphml` (undirected routing), `UM_road_graph.graphml` (directed), hotspots `UTP_*`, `UM_*` | `simulator/runners/w5/` | `experiments/w5_experiments_1_3/` |
| Directed routing (T1D) | B | UTP graph, directed and undirected | `simulator/runners/t1d/` | `experiments/t1d_directed_routing/` |
| Experiments 4–5 (W9 CONF-A, CONF-C) | C (UTP, UM) | both graphs, directed | `simulator/runners/w9/` | `experiments/w9_experiments_4_5/` |
| W4 (historical) and W4 computational reproduction | A | UM graph, hotspots `UM_*` | `simulator/runners/w4/` | `experiments/w4_historical/`, `experiments/w4_computational_reproduction/` |

Frozen runtime environments: `environment/simulator_runtime/W4_W5_requirements-freeze.txt` (engine A) and `experiments/t1d_directed_routing/implementation_records/T1D_ENVIRONMENT_LOCK.json` (engine B, Python 3.14.4).

## Model

Two campus road networks, Universiti Teknologi PETRONAS (UTP, 474 nodes) and Universiti Malaya (UM, 331 nodes), are length-weighted road graphs. Twelve vehicles and six charging ports are split over three depots: fleet vectors F0 = (4,4,4), F+ = (2,4,6), F− = (6,4,2) and port vectors P0 = (2,2,2), P+ = (1,2,3), P− = (3,2,1). Matching signs are aligned allocations; opposite signs are opposed.

Demand: N origin–destination requests drawn from scenario-weighted hotspots (nominal, academic, hostel), released at seeded uniform times over 1,800 s. Maximum pickup wait 480 s; boarding and alighting dwell 10 s and 5 s; six passengers per vehicle.

Dispatch: feasible pickup and drop-off insertions; cost C = ΔE/100 Wh + Δt/600 s (α = β = 1, γ = 0); greedy or Hungarian assignment.

Energy: mass 825 + 80 n_p kg; traction force m g C_rr + ½ ρ C_d A v² + λ m a with C_rr 0.012, C_d 0.50, A 2 m², ρ 1.23 kg/m³, λ 1.20; battery withdrawal max(0, F) ℓ / (3600 η) + P_aux Δt / 3600 with η 0.90 and P_aux 50 W; no regeneration, no gradient. Battery 9 kWh with a 20% (1,800 Wh) reserve. Speed cap 22 km/h; acceleration 0.8 and braking 1.5 m/s²; motor 4 kW, 55 Nm.

Charging: 1,500 W chargers, stored-energy rate (1500 − 50) · 0.85 / 3600 Wh/s up to 80% SOC, linear taper to 0.10 of that rate at 100%; charging starts at or below 80% and stops at 95%; grid and storage efficiencies 0.90 and 0.85.

Station selection: a station is feasible if service energy + return energy + reserve ≤ battery energy along a reachable path. The baseline selector takes the feasible station with the shortest predicted return time. The queue-pressure selector (Experiment 3) penalises stations by Q_j = max(0, o_j + q_j + 1 − p_j) / p_j.

Experiment 4's effective energy model replaces C_rr with 0.02823, a grade-aware coefficient fitted to the ESOGU-ML5EV dataset (`results/external/`). It is a stress setting from another vehicle, not a calibration of the target vehicle.

The complete equations, parameter justifications and limitations are in the article.
