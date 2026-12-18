# Exact excerpts from authenticated T1D engine
SHA256: 5e5219df43f1bbb2ba493d85b1bb50cea6486eaebb0966ac29d8b03760a924a4

### derive_trial_seed — lines 177–205

```python
def derive_trial_seed(trial_seed, stream):
    """Derive a reproducible 128-bit seed for one named stream."""
    from numpy.random import SeedSequence

    if (
        isinstance(trial_seed, bool)
        or not isinstance(trial_seed, int)
        or trial_seed < 0
    ):
        raise ValueError(
            "The trial seed must be a non-negative integer."
        )

    if stream not in SEED_STREAM_IDS:
        raise ValueError(f"Unknown random stream: {stream!r}")

    sequence = SeedSequence([
        SEED_DERIVATION_VERSION,
        trial_seed,
        SEED_STREAM_IDS[stream],
    ])

    words = sequence.generate_state(4)

    # Explicit word order avoids depending on machine byte order.
    return sum(
        int(word) << (32 * index)
        for index, word in enumerate(words)
    )
```

### _research_charger_port_mapping — lines 1539–1576

```python
def _research_charger_port_mapping():
    """Return validated finite charging-port counts for active stations."""
    if _RESEARCH_DEPOT_CONFIGURATION is None:
        return {}

    active_ids, _initial_ids = _RESEARCH_DEPOT_CONFIGURATION

    overrides = RESEARCH_CHARGER_PORT_COUNTS

    if type(overrides) is not dict:
        raise ValueError("Research charging ports must be a dictionary.")

    if set(overrides) - set(active_ids):
        raise ValueError("Port count specified for inactive station.")

    ports = {
        pid: overrides.get(pid, 1)
        for pid in active_ids
    }

    if any(type(count) is not int or count < 1 for count in ports.values()):
        raise ValueError("Each active station needs a positive integer port count.")

    start = RESEARCH_CHARGE_START_SOC_FRACTION
    stop = RESEARCH_CHARGE_STOP_SOC_FRACTION

    if (
        isinstance(start, bool)
        or isinstance(stop, bool)
        or not isinstance(start, (int, float))
        or not isinstance(stop, (int, float))
        or not math.isfinite(start)
        or not math.isfinite(stop)
        or not 0 < start < stop <= 1
    ):
        raise ValueError("Require 0 < charging start SOC < stop SOC <= 1.")

    return ports
```

### configure_research_depots — lines 5476–5542

```python
def configure_research_depots(active_ids, initial_ids):
    """Set active stations independently from 12 initial UGV homes."""
    global _RESEARCH_DEPOT_CONFIGURATION

    if BENCHMARK_DEPOT is None:
        raise RuntimeError("Depot catalog not initialized.")

    if not isinstance(active_ids, (tuple, list)):
        raise ValueError("active_ids must be a list or tuple.")

    if not isinstance(initial_ids, (tuple, list)):
        raise ValueError("initial_ids must be a list or tuple.")

    active = tuple(active_ids)
    initial = tuple(initial_ids)

    if not 1 <= len(active) <= 3:
        raise ValueError("Require 1, 2, or 3 active stations.")

    if len(initial) != 12:
        raise ValueError("Require exactly 12 initial UGVs.")

    if any(
        type(pid) is not str
        or not pid
        or pid.strip() != pid
        for pid in active + initial
    ):
        raise ValueError("Invalid parking ID.")

    if len(set(active)) != len(active):
        raise ValueError("Duplicate active station ID.")

    rows = BENCHMARK_DEPOT["candidates"]
    candidates = {
        str(row["parking_id"]): row
        for row in rows
    }

    if len(candidates) != len(rows):
        raise ValueError("Duplicate parking catalog IDs.")

    unknown = set(active) - set(candidates)

    if unknown:
        raise ValueError(
            f"Unknown active stations: {sorted(unknown)}"
        )

    outside = set(initial) - set(active)

    if outside:
        raise ValueError(
            f"Initial vehicles outside active stations: {sorted(outside)}"
        )

    nodes = [
        int(candidates[pid]["node"])
        for pid in active
    ]

    if len(nodes) != len(set(nodes)):
        raise ValueError("Active stations share a graph node.")

    _RESEARCH_DEPOT_CONFIGURATION = (active, initial)

    return _RESEARCH_DEPOT_CONFIGURATION
```

### _research_select_station — lines 6145–6189

```python
    def _research_select_station(
        self,
        vehicle,
        final_node,
        remaining_service_energy_Wh,
        return_mass_kg,
        *,
        objective="time",
    ):
        """Select an energy-feasible active charging station.

        Research adapter only. Existing engine call sites
        remain unchanged until coordinated integration.
        """
        if __package__:
            from .flexible_depot_policy import select_feasible_station
        else:
            from flexible_depot_policy import select_feasible_station

        backend = self.b

        stations = [
            {
                "parking_id": str(row["parking_id"]),
                "node": int(row["node"]),
            }
            for row in backend._v2_active_depots()
        ]

        reserve = (
            float(backend.BATTERY_CAPACITY_WH)
            * float(backend.BATTERY_RESERVE_FRACTION)
        )

        return select_feasible_station(
            source_node=int(final_node),
            active_stations=stations,
            soc_Wh=float(vehicle.soc_Wh),
            reserve_Wh=reserve,
            service_energy_Wh=remaining_service_energy_Wh,
            leg_predictor=lambda u, v: self._leg(
                u, v, return_mass_kg
            ),
            objective=objective,
        )
```

### _research_plan_terminal_charge — lines 6614–6698

```python
    def _research_plan_terminal_charge(
        self,
        vehicle,
        terminal_node,
        service_duration_s,
        service_energy_Wh,
        return_mass_kg,
        *,
        objective="time",
    ):
        """Predict service plus an energy-feasible charging return.

        This is a side-effect-free planning method.

        It neither commits a station nor changes vehicle movement.
        The result may later be stored with an accepted route plan.
        """
        b = self.b

        if getattr(b, "_RESEARCH_DEPOT_CONFIGURATION", None) is None:
            raise RuntimeError(
                "Flexible charging prediction requires research mode."
            )

        if type(terminal_node) is not int:
            raise ValueError("Terminal node must be an integer.")

        values = (
            ("service duration", service_duration_s),
            ("service energy", service_energy_Wh),
            ("return mass", return_mass_kg),
        )

        for name, value in values:
            if isinstance(value, bool):
                raise ValueError(f"Invalid {name}.")

            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"Invalid {name}.") from None

            if not math.isfinite(number) or number < 0:
                raise ValueError(f"Invalid {name}.")

        if float(return_mass_kg) <= 0:
            raise ValueError("Return mass must be positive.")

        choice = self._research_select_station(
            vehicle,
            terminal_node,
            float(service_energy_Wh),
            float(return_mass_kg),
            objective=objective,
        )

        if choice is None:
            return None

        service_duration = float(service_duration_s)
        service_energy = float(service_energy_Wh)
        total_duration = service_duration + choice.travel_time_s
        total_energy = service_energy + choice.travel_energy_Wh

        if not math.isfinite(total_duration):
            raise ValueError("Predicted total duration is invalid.")

        if not math.isfinite(total_energy):
            raise ValueError("Predicted total energy is invalid.")

        return {
            "charging_station_id": choice.parking_id,
            "charging_node": choice.node,
            "station_choice": choice,
            "service_duration_s": service_duration,
            "service_energy_Wh": service_energy,
            "return_duration_s": choice.travel_time_s,
            "return_energy_Wh": choice.travel_energy_Wh,
            "duration": total_duration,
            "energy": total_energy,
            "required_energy_Wh": choice.required_total_Wh,
            "predicted_remaining_SOC_Wh": (
                choice.predicted_remaining_SOC_Wh
            ),
        }
```

### _predict — lines 6700–6791

```python
    def _predict(self, m, stops):
        """Predict all remaining stops and the final return to depot."""
        b = self.b
        state = self.states[m.id]
        masses = b.stop_plan_masses(m, stops)
        elapsed = 0.0
        energy = 0.0
        pickups = {}
        drops = {}
        source = m.node

        for index, stop in enumerate(stops):
            if index == 0 and state.leg is not None:
                if stop != state.target:
                    raise ValueError(
                        "Cannot replace the current service destination."
                    )

                leg = state.leg
                travel_s = max(
                    0.0, leg.duration - state.leg_elapsed
                )
                travel_e = max(
                    0.0, leg.energy - state.leg_energy
                )
                dwell = (
                    state.dwell_remaining
                    if state.dwell_remaining is not None
                    else self._dwell(stop)
                )
            else:
                leg = self._leg(source, stop.node, masses[index])

                if leg is None:
                    return None

                travel_s = leg.duration
                travel_e = leg.energy
                dwell = self._dwell(stop)

            elapsed += travel_s + dwell
            energy += travel_e + DWELL_AUX_POWER_W * dwell / 3600.0

            if stop.kind == "pickup":
                pickups[stop.request_id] = elapsed
            else:
                drops[stop.request_id] = elapsed

            source = stop.node

        if getattr(b, "_RESEARCH_DEPOT_CONFIGURATION", None) is not None:
            # A committed return leg cannot be interrupted.
            if state.leg is not None and state.target is None:
                return None

            terminal = self._research_plan_terminal_charge(
                m,
                int(source),
                elapsed,
                energy,
                float(masses[-1]),
            )

            if terminal is None:
                return None

            return {
                "duration": terminal["duration"],
                "energy": terminal["energy"],
                "pickups": pickups,
                "drops": drops,
                "charging_station_id": terminal["charging_station_id"],
                "charging_node": terminal["charging_node"],
                "station_choice": terminal["station_choice"],
                "required_energy_Wh": terminal["required_energy_Wh"],
            }

        home = self._leg(
            source,
            b.vehicle_home_node(m),
            masses[-1],
        )

        if home is None:
            return None

        return {
            "duration": elapsed + home.duration,
            "energy": energy + home.energy,
            "pickups": pickups,
            "drops": drops,
        }
```

### finalise_requests — lines 8627–8701

```python
    def finalise_requests(self):
        b = self.b

        if not b.all_requests_and_vehicles_settled():
            return

        # One terminal request writer. This preserves observed
        # assignment/pickup timing for unfinished requests.
        # Already-written records are ignored.
        b.finalise_uncompleted_request_records()

        for vid, m in b.movers.items():
            record = b.RUN["vehicle_records"][vid]
            balance = (
                self.initial_soc[vid]
                + record["energy_charged_Wh"]
                - record["energy_consumed_Wh"]
            )

            if not math.isclose(
                balance,
                m.soc_Wh,
                abs_tol=1e-6,
                rel_tol=1e-9,
            ):
                raise RuntimeError(
                    f"Vehicle {vid} battery balance failed."
                )

        blocked_request_ids = sorted({
            rid for _, rid in self.energy_blocked_pairs
        })

        self._csv(
            "energy_feasibility_summary.csv",
            [{
                "schema_version": 1,
                "run_id": self.run_id,
                "scenario": b.CURRENT_SCENARIO,
                "algorithm": b.ASSIGNMENT_METHOD,
                "trial_seed": b.TRIAL_SEED,
                "pair_evaluations": self.pair_evaluations,
                "feasible_pair_evaluations": (
                    self.feasible_pair_evaluations
                ),
                "energy_blocked_pair_evaluations": (
                    self.energy_blocked_pair_evaluations
                ),
                "other_infeasible_pair_evaluations": (
                    self.pair_evaluations
                    - self.feasible_pair_evaluations
                    - self.energy_blocked_pair_evaluations
                ),
                "non_energy_feasible_insertions": (
                    self.non_energy_feasible_insertions
                ),
                "energy_blocked_insertions": (
                    self.energy_blocked_insertions
                ),
                "unique_energy_blocked_pairs": (
                    len(self.energy_blocked_pairs)
                ),
                "requests_with_any_energy_blocked_pair": (
                    len(blocked_request_ids)
                ),
                "energy_blocked_request_ids": json.dumps(
                    blocked_request_ids
                ),
            }],
        )

        self._csv(
            "pool_energy_summary.csv",
            [self.energy_summary()],
        )
```
