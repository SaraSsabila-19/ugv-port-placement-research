"""Pure flexible charging-station selection policy.

This module does not mutate vehicle state or perform charging.
The calling simulator supplies its own route-energy predictor.

All stations supplied by the caller must be active stations.
"""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class StationChoice:
    parking_id: str
    node: int
    travel_time_s: float
    travel_energy_Wh: float
    required_total_Wh: float
    predicted_remaining_SOC_Wh: float


def _finite_nonnegative(value, name):
    if isinstance(value, bool):
        raise ValueError(f"{name} cannot be boolean")

    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f"{name} must be numeric") from None

    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{name} must be finite and nonnegative")

    return number


def select_feasible_station(
    *,
    source_node,
    active_stations,
    soc_Wh,
    reserve_Wh,
    service_energy_Wh,
    leg_predictor,
    objective="time",
):
    """Select a reachable active charging station.

    source_node:
        Road node after completion of the planned service route.

    soc_Wh:
        Current battery energy at the time of prediction.

    service_energy_Wh:
        Predicted remaining energy to finish the service route.

    reserve_Wh:
        Minimum battery energy that must remain.

    leg_predictor:
        Function(from_node, to_node) returning an object with
        .energy and .duration, or None if unreachable.

    objective:
        "time" minimizes return duration.
        "energy" minimizes return driving energy.

    Returns StationChoice or None if no station is feasible.

    No station congestion or plug-capacity model is assumed.
    """

    if not isinstance(source_node, int) or isinstance(source_node, bool):
        raise ValueError("source_node must be an integer")

    if not callable(leg_predictor):
        raise ValueError("leg_predictor must be callable")

    if objective not in ("time", "energy"):
        raise ValueError("objective must be 'time' or 'energy'")

    soc = _finite_nonnegative(soc_Wh, "soc_Wh")
    reserve = _finite_nonnegative(reserve_Wh, "reserve_Wh")
    service = _finite_nonnegative(
        service_energy_Wh, "service_energy_Wh"
    )

    if soc + 1e-9 < reserve + service:
        return None

    stations = list(active_stations)

    if not stations:
        raise ValueError("At least one active station is required")

    seen_ids = set()
    feasible = []

    for station in stations:
        parking_id = str(station["parking_id"]).strip()
        node = station["node"]

        if not parking_id:
            raise ValueError("Station parking_id is empty")

        if parking_id in seen_ids:
            raise ValueError("Duplicate station parking_id")

        seen_ids.add(parking_id)

        if not isinstance(node, int) or isinstance(node, bool):
            raise ValueError("Station node must be an integer")

        if source_node == node:
            energy = 0.0
            duration = 0.0
        else:
            leg = leg_predictor(source_node, node)

            if leg is None:
                continue

            energy = _finite_nonnegative(
                leg.energy, "predicted station-leg energy"
            )
            duration = _finite_nonnegative(
                leg.duration, "predicted station-leg duration"
            )

        required = service + energy + reserve

        if required > soc + 1e-9:
            continue

        remaining = soc - service - energy

        feasible.append(
            StationChoice(
                parking_id=parking_id,
                node=node,
                travel_time_s=duration,
                travel_energy_Wh=energy,
                required_total_Wh=required,
                predicted_remaining_SOC_Wh=remaining,
            )
        )

    if not feasible:
        return None

    if objective == "time":
        key = lambda c: (
            c.travel_time_s,
            c.travel_energy_Wh,
            c.parking_id,
        )
    else:
        key = lambda c: (
            c.travel_energy_Wh,
            c.travel_time_s,
            c.parking_id,
        )

    return min(feasible, key=key)


def self_test():
    print("===== DEPOT-20 POLICY UNIT TESTS =====")

    @dataclass
    class DummyLeg:
        duration: float
        energy: float

    routes = {
        (1, 2): DummyLeg(duration=2.0, energy=90.0),
        (1, 3): DummyLeg(duration=10.0, energy=5.0),
        (1, 4): None,
    }

    def predict(u, v):
        return routes.get((u, v))

    stations = [
        {"parking_id": "P02", "node": 2},
        {"parking_id": "P08", "node": 3},
        {"parking_id": "P16", "node": 4},
    ]

    def choose(soc, service=0, source=1, objective="time"):
        return select_feasible_station(
            source_node=source,
            active_stations=stations,
            soc_Wh=soc,
            reserve_Wh=20,
            service_energy_Wh=service,
            leg_predictor=predict,
            objective=objective,
        )

    # A fast station is not necessarily energy-feasible.
    choice = choose(100)
    assert choice is not None
    assert choice.parking_id == "P08"
    assert choice.predicted_remaining_SOC_Wh >= 20
    print("PASS: Reject energy-infeasible faster station")

    # When both are feasible, the time objective picks P02.
    choice = choose(200)
    assert choice is not None
    assert choice.parking_id == "P02"
    print("PASS: Minimum-time feasible station")

    # Energy objective picks the lower-energy station.
    choice = choose(200, objective="energy")
    assert choice is not None
    assert choice.parking_id == "P08"
    print("PASS: Minimum-energy feasible station")

    # Remaining service energy must be included.
    assert choose(100, service=76) is None
    print("PASS: Include remaining service energy")

    # A vehicle already at an active station needs no driving.
    choice = choose(100, source=3)
    assert choice is not None
    assert choice.parking_id == "P08"
    assert choice.travel_energy_Wh == 0
    print("PASS: Vehicle already at charging station")

    # Unreachable stations cannot be selected.
    unreachable = select_feasible_station(
        source_node=1,
        active_stations=[stations[2]],
        soc_Wh=200,
        reserve_Wh=20,
        service_energy_Wh=0,
        leg_predictor=predict,
    )
    assert unreachable is None
    print("PASS: Reject unreachable station")

    # Invalid numerical inputs fail safely.
    try:
        choose(float("nan"))
    except ValueError:
        print("PASS: Reject invalid battery value")
    else:
        raise AssertionError("NaN battery value was accepted")

    # Duplicate station IDs must fail rather than create ambiguity.
    try:
        select_feasible_station(
            source_node=1,
            active_stations=[stations[0], stations[0]],
            soc_Wh=200,
            reserve_Wh=20,
            service_energy_Wh=0,
            leg_predictor=predict,
        )
    except ValueError:
        print("PASS: Reject duplicate station IDs")
    else:
        raise AssertionError("Duplicate station IDs accepted")

    print("ALL DEPOT-20 UNIT TESTS PASSED")


if __name__ == "__main__":
    self_test()
