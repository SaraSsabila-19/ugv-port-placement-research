"""Draft W5E deterministic queue-pressure station selector.

Pure, no state mutation. The caller supplies the existing selector and the
read-only ChargingPortAllocator.statistics() snapshot. Not an execution release.
"""
from fractions import Fraction
import copy
import math


def select_queue_pressure(*, baseline_selector, allocator_snapshot, vehicle_id,
                          source_node, active_stations, soc_Wh, reserve_Wh,
                          service_energy_Wh, leg_predictor, objective='time'):
    """Minimize projected immediate excess contenders per port, then baseline ties.

    Snapshot is the most recent completed charging allocation tick. Count occupied
    ports and queued vehicles, excluding the focal vehicle, add one for that focal
    vehicle, and score max(0, count-capacity)/capacity. This is a dimensionless
    pressure proxy, not predicted delay, and uses no future arrivals or outcomes.
    Every candidate uses the existing energy-feasibility selector. The selected
    object is the original StationChoice class. The time objective is unchanged
    as the tie-break; other objectives are not part of the proposed intervention.
    """
    if objective != 'time' or not callable(baseline_selector):
        raise ValueError('W5E draft requires time objective and baseline selector')
    if type(vehicle_id) is not int or vehicle_id < 1:
        raise ValueError('Invalid focal vehicle ID')
    stations = list(active_stations)
    ids = [str(s['parking_id']).strip() for s in stations]
    if not ids or not all(ids) or len(ids) != len(set(ids)):
        raise ValueError('Invalid active station IDs')
    ports = allocator_snapshot['ports_by_station']
    occupied = allocator_snapshot['occupied']
    waiting = allocator_snapshot['waiting_since']
    if set(ids) != set(ports) or set(ids) != set(occupied):
        raise ValueError('Allocator stations differ from active stations')
    counts = dict.fromkeys(ids, 0)
    seen = set()
    for s in ids:
        cap = ports[s]
        if type(cap) is not int or cap < 1 or len(occupied[s]) > cap:
            raise ValueError('Invalid station capacity or occupancy')
        for v in occupied[s]:
            if type(v) is not int or v < 1 or v in seen:
                raise ValueError('Invalid or duplicate occupant')
            seen.add(v)
            if v != vehicle_id:
                counts[s] += 1
    for v, (s, since) in waiting.items():
        if (type(v) is not int or v < 1 or v in seen or s not in counts
                or isinstance(since, bool) or not math.isfinite(since) or since < 0):
            raise ValueError('Invalid waiting record')
        seen.add(v)
        if v != vehicle_id:
            counts[s] += 1
    choices = []
    for station, s in zip(stations, ids):
        choice = baseline_selector(source_node=source_node, active_stations=[station],
            soc_Wh=soc_Wh, reserve_Wh=reserve_Wh, service_energy_Wh=service_energy_Wh,
            leg_predictor=leg_predictor, objective='time')
        if choice is not None:
            pressure = Fraction(max(0, counts[s]+1-ports[s]), ports[s])
            choices.append((pressure, choice.travel_time_s, choice.travel_energy_Wh,
                            choice.parking_id, choice))
    return min(choices, key=lambda row: row[:4])[-1] if choices else None


def self_test(baseline_selector):
    from types import SimpleNamespace
    stations = [{'parking_id':'A','node':2},{'parking_id':'B','node':3}]
    routes = {(1,2):SimpleNamespace(duration=2.,energy=90.),
              (1,3):SimpleNamespace(duration=10.,energy=5.)}
    snap={'ports_by_station':{'A':1,'B':2},'occupied':{'A':(), 'B':()},'waiting_since':{}}
    args=dict(baseline_selector=baseline_selector,vehicle_id=99,source_node=1,
              active_stations=stations,soc_Wh=200.,reserve_Wh=20.,service_energy_Wh=0.,
              leg_predictor=lambda u,v:routes.get((u,v)))
    def choose(s, **kw):
        before=copy.deepcopy(s); result=select_queue_pressure(allocator_snapshot=s,**(args|kw))
        assert s==before
        return result
    assert choose(snap).parking_id=='A'
    full=copy.deepcopy(snap);full['occupied']['A']=(1,)
    assert choose(full).parking_id=='B'
    assert choose(full,vehicle_id=1).parking_id=='A'
    both=copy.deepcopy(full);both['occupied']['B']=(2,3)
    assert choose(both).parking_id=='B'
    both['waiting_since']={4:('B',1.),5:('B',1.)}
    assert choose(both).parking_id=='A'
    assert choose(snap,soc_Wh=100.).parking_id=='B'
    assert choose(snap,soc_Wh=20.) is None
    assert choose(full,leg_predictor=lambda u,v:routes.get((u,v)) if v==2 else None).parking_id=='A'
    assert choose(snap,active_stations=stations[::-1]).parking_id=='A'
    invalid=copy.deepcopy(full);invalid['waiting_since']={1:('B',1.)}
    try:choose(invalid)
    except ValueError:pass
    else:raise AssertionError('Duplicate vehicle accepted')
    invalid=copy.deepcopy(full);invalid['occupied']['A']=(1,2)
    try:choose(invalid)
    except ValueError:pass
    else:raise AssertionError('Overcapacity accepted')
    try:choose(snap,objective='energy')
    except ValueError:pass
    else:raise AssertionError('Unapproved objective accepted')
    return {'status':'PURE_POLICY_UNIT_TEST_PASS','checks':12,'simulations_executed':0,
            'confirmatory_execution_authorised':False}
