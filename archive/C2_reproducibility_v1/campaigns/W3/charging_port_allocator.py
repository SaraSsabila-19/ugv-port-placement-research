"""Deterministic, tick-synchronous charging-port allocation.

Research-only helper. This module does not alter the vehicle model,
battery physics, routing logic, existing charging sessions or results.

The caller must provide one complete fleet snapshot per simulation tick.
Vehicles may request charging only when stationary at an active station.
Departing or fully charged vehicles must stop requesting a port.

Port capacities are explicit experimental assumptions.
"""

import math
from copy import deepcopy
from collections.abc import Mapping


FIFO = 'fifo_arrival_tick_vehicle_id'
LOW_SOC = 'lowest_soc_then_arrival_tick_vehicle_id'

class ChargingPortAllocator:
    """Non-preemptive station queues; explicit, auditable admission priority."""

    def __init__(self, ports_by_station, policy=FIFO):
        if policy not in (FIFO, LOW_SOC):
            raise ValueError('Unknown charging priority')
        self.policy = policy
        self._grant_audit = []
        if (
            not isinstance(ports_by_station, Mapping)
            or not ports_by_station
        ):
            raise ValueError(
                "Supply a nonempty station-to-port mapping."
            )

        ports = {}

        for station, count in ports_by_station.items():
            if (
                type(station) is not str
                or not station
                or station.strip() != station
                or type(count) is not int
                or count < 1
            ):
                raise ValueError(
                    "Station IDs and port counts are invalid."
                )

            ports[station] = count

        self.ports_by_station = dict(sorted(ports.items()))

        self._occupied = {
            station: []
            for station in self.ports_by_station
        }

        self._waiting_since = {}
        self._last_tick_s = None
        self._ticks = 0

        self._grants = {
            station: 0
            for station in self.ports_by_station
        }

        self._releases = {
            station: 0
            for station in self.ports_by_station
        }

        self._peak_occupancy = {
            station: 0
            for station in self.ports_by_station
        }

        self._peak_queue = {
            station: 0
            for station in self.ports_by_station
        }

        self._queued_vehicle_seconds = {
            station: 0.0
            for station in self.ports_by_station
        }

        self._admitted_wait_seconds = {
            station: 0.0
            for station in self.ports_by_station
        }

    def allocate(self, now_s, dt_s, requests, soc_by_vehicle):
        """Allocate ports once per tick.

        requests:
            {vehicle_id: (station_id, wants_port)}

        Missing vehicles, and vehicles with wants_port=False,
        release their ports and leave station queues.

        A vehicle retains its allocated port while requesting it.

        FIFO orders by arrival tick then ID; LOW_SOC by current Wh,
        arrival tick, then ID. All SOC values are from the same tick.

        The returned snapshot is independent from internal lists.
        """

        if (
            isinstance(now_s, bool)
            or isinstance(dt_s, bool)
            or not isinstance(now_s, (int, float))
            or not isinstance(dt_s, (int, float))
            or not math.isfinite(now_s)
            or not math.isfinite(dt_s)
            or now_s < 0
            or dt_s <= 0
            or (
                self._last_tick_s is not None
                and now_s <= self._last_tick_s + 1e-10
            )
        ):
            raise ValueError(
                "Tick times must be finite, have positive duration "
                "and increase monotonically."
            )

        if not isinstance(requests, Mapping):
            raise TypeError(
                "Fleet charging requests must be a mapping."
            )

        if not isinstance(soc_by_vehicle, Mapping) or set(soc_by_vehicle)!=set(requests):
            raise ValueError('SOC must cover exactly the charging snapshot')
        if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in soc_by_vehicle.values()):
            raise ValueError('Invalid SOC snapshot')

        # Validate all requests before changing allocator state.
        contenders = {}

        for vehicle_id, request in requests.items():
            if type(vehicle_id) is not int or vehicle_id < 1:
                raise ValueError(
                    "Vehicle IDs must be positive integers."
                )

            if (
                not isinstance(request, (tuple, list))
                or len(request) != 2
            ):
                raise ValueError(
                    "Every request must be "
                    "(station_id, wants_port)."
                )

            station, wants_port = request

            if station not in self.ports_by_station:
                raise ValueError(
                    "Request refers to an inactive charging station."
                )

            if type(wants_port) is not bool:
                raise ValueError(
                    "wants_port must be a boolean."
                )

            if wants_port:
                contenders[vehicle_id] = station

        # Preserve existing port holders only while eligible.
        occupied_ids = set()

        for station in self.ports_by_station:
            retained = [
                vid
                for vid in self._occupied[station]
                if contenders.get(vid) == station
            ]

            self._releases[station] += (
                len(self._occupied[station]) - len(retained)
            )

            self._occupied[station] = retained
            occupied_ids.update(retained)

        # Canceled requests and station changes lose queue priority.
        self._waiting_since = {
            vid: (station, since)
            for vid, (station, since) in self._waiting_since.items()
            if (
                contenders.get(vid) == station
                and vid not in occupied_ids
            )
        }

        for vid, station in contenders.items():
            if (
                vid not in occupied_ids
                and vid not in self._waiting_since
            ):
                self._waiting_since[vid] = (
                    station,
                    float(now_s),
                )

        new_grants = {
            station: []
            for station in self.ports_by_station
        }

        waiting = {}

        # All station decisions use the same synchronized snapshot.
        for station, capacity in self.ports_by_station.items():
            pending = sorted(
                (
                    vid
                    for vid, wanted_station in contenders.items()
                    if (
                        wanted_station == station
                        and vid not in occupied_ids
                    )
                ),
                key=lambda vid: ((float(soc_by_vehicle[vid]),) if self.policy==LOW_SOC else ()) + (self._waiting_since[vid][1],vid),
            )

            free_ports = (
                capacity - len(self._occupied[station])
            )

            if free_ports < 0:
                raise RuntimeError(
                    "Charging station exceeds port capacity."
                )

            if free_ports and pending:
                self._grant_audit.append({
                    'now_s':float(now_s), 'station':station, 'free_ports':free_ports,
                    'retained':list(self._occupied[station]),
                    'candidates':[{'vehicle_id':vid,'soc_Wh':float(soc_by_vehicle[vid]),'since_s':self._waiting_since[vid][1]} for vid in pending],
                    'granted':list(pending[:free_ports]),
                })

            for vid in pending[:free_ports]:
                _, since = self._waiting_since.pop(vid)

                self._admitted_wait_seconds[station] += max(
                    0.0,
                    float(now_s) - since,
                )

                self._occupied[station].append(vid)
                occupied_ids.add(vid)
                new_grants[station].append(vid)

                self._grants[station] += 1

            waiting[station] = tuple(
                pending[free_ports:]
            )

            self._queued_vehicle_seconds[station] += (
                len(waiting[station]) * dt_s
            )

            self._peak_queue[station] = max(
                self._peak_queue[station],
                len(waiting[station]),
            )

            self._peak_occupancy[station] = max(
                self._peak_occupancy[station],
                len(self._occupied[station]),
            )

        self._last_tick_s = float(now_s)
        self._ticks += 1

        return {
            "now_s": float(now_s),
            "plugged_vehicle_ids": tuple(
                sorted(occupied_ids)
            ),
            "occupied": {
                station: tuple(self._occupied[station])
                for station in self.ports_by_station
            },
            "waiting": waiting,
            "new_grants": {
                station: tuple(new_grants[station])
                for station in self.ports_by_station
            },
        }

    def statistics(self):
        """Return copies of port and queue measurements."""

        return {
            'policy':self.policy,
            'grant_audit':deepcopy(self._grant_audit),
            "ticks": self._ticks,
            "ports_by_station": dict(
                self.ports_by_station
            ),
            "occupied": {
                station: tuple(values)
                for station, values in self._occupied.items()
            },
            "waiting_since": dict(
                self._waiting_since
            ),
            "grants_by_station": dict(
                self._grants
            ),
            "releases_by_station": dict(
                self._releases
            ),
            "peak_occupancy": dict(
                self._peak_occupancy
            ),
            "peak_queue": dict(
                self._peak_queue
            ),
            "queued_vehicle_seconds": dict(
                self._queued_vehicle_seconds
            ),
            "admitted_wait_seconds": dict(
                self._admitted_wait_seconds
            ),
        }
