"""Bounded isolated vehicle component fixtures; no scheduler, dispatch or engine advance."""
import math
from collections import OrderedDict, deque
from types import SimpleNamespace


def check(ok, msg):
    if not ok: raise RuntimeError(msg)


def near(a,b,tol=1e-6):
    return math.isclose(a,b,rel_tol=0,abs_tol=tol)


def run_fixture(b, profile, scenario, cell):
    # Fresh synthetic vehicle and memory-only records, restored before returning.
    names=('RUN','movers','exec_q','mover_velocity','total_energy_consumed','total_idle_time','total_charging_cost','_CHARGING_SESSIONS','_CHARGING_ROWS')
    saved={n:getattr(b,n) for n in names}
    try:
        from charging_port_allocator import ChargingPortAllocator
        rows=b._v2_active_depots(); nodes={r['parking_id']:r['node'] for r in rows}
        home=profile['role_ids'][0]; src=nodes[home]; reserve=b.BATTERY_CAPACITY_WH*b.BATTERY_RESERVE_FRACTION
        support=sorted(b._hotspot_node_weights()); dst=next(v for v in support if v not in nodes.values())
        m=SimpleNamespace(id=1,home_depot_id=home,home_depot_node=src,node=src,soc_Wh=2250.,mass_kg=b.UGV_EMPTY_MASS_KG,speed_kph=0.,_edge_u=None,_edge_v=None,_edge_prog=0.,lon=b.G.nodes[src]['x'],lat=b.G.nodes[src]['y'])
        b.RUN={'run_id':'R18.11-FIXTURE','trial_seed':101,'trial_index':0,'algo':'fixture','charging_event_counter':0,'grid_import_Wh':0.}
        b.movers={1:m};b.exec_q={1:deque()};b.mover_velocity={1:0.};b.total_energy_consumed=b.total_idle_time=b.total_charging_cost=0.
        b._CHARGING_SESSIONS={};b._CHARGING_ROWS=[];b.initialise_vehicle_records()
        e=object.__new__(b.SharedRideEngine);e.b=b;e.leg_cache=OrderedDict();e.states={1:b.VehicleState()}
        # Independently rank feasible station choices using predicted directed legs.
        available=[]
        for pid,node in nodes.items():
            leg=e._leg(dst,node,m.mass_kg)
            if leg is not None and leg.energy+reserve<=m.soc_Wh+1e-9:
                available.append((leg.duration,leg.energy,pid,node))
        check(bool(available),'No feasible station in fixture')
        choice=e._research_select_station(m,dst,0.,m.mass_kg)
        check(choice is not None and choice.parking_id==min(available)[2],'Station ranking mismatch')
        check(e._research_commit_charging_station(m,choice)==choice.node,'Commitment mismatch')
        check(e._research_committed_charging_node(m)==choice.node,'Commitment readback mismatch')
        e._research_clear_charging_station(m);check(e._research_committed_charging_node(m) is None,'Commitment clear mismatch')
        check(e._research_select_station(m,dst,m.soc_Wh,m.mass_kg) is None,'Infeasible service accepted')
        # Actual frozen movement and withdrawal primitives, with independently split phase kinematics.
        # No call to SharedRideEngine.advance/step/dispatch or any scheduler.
        legs=[]
        for a,z in ((src,dst),(dst,choice.node)):
            check(m.node==a,'Unexpected source location')
            leg=e._leg(a,z,m.mass_kg);check(leg is not None and len(leg.nodes)>1,'Missing fixture leg')
            b.set_route(m,list(leg.nodes));check(all(b.G.has_edge(u,v) for u,v in b.exec_q[1]),'Illegal directed edge')
            before=m.soc_Wh; ds_total=energy_total=elapsed=0.
            for phase in leg.phases:
                dt=phase.duration/2
                for t in (0.,dt):
                    v0=phase.speed+phase.acceleration*t;v1=v0+phase.acceleration*dt
                    ds=max(0.,(v0+v1)*dt/2);en=b.calculate_driving_energy_Wh(phase.force,ds,dt)
                    e._withdraw(m,en);e._position(m,ds);ds_total+=ds;energy_total+=en;elapsed+=dt
            # Only remove numerical residual distance, not a real motion deficit.
            remaining=sum(float(b.safe_edge_data(u,v)['length'])*(1-m._edge_prog if i==0 and m._edge_u is not None else 1) for i,(u,v) in enumerate(b.exec_q[1]))
            check(remaining<=1e-6,'Unfinished leg exceeds rounding tolerance')
            if remaining>0: e._position(m,remaining+1e-10)
            check(m.node==z and not b.exec_q[1],'Incorrect movement endpoint')
            check(near(m.lon,b.G.nodes[z]['x']) and near(m.lat,b.G.nodes[z]['y']),'Endpoint geometry mismatch')
            check(near(ds_total,leg.distance) and near(elapsed,leg.duration) and near(energy_total,leg.energy) and near(before-m.soc_Wh,energy_total),'Movement ledger mismatch')
            legs.append(dict(source=a,destination=z,distance_m=ds_total,duration_s=elapsed,energy_Wh=energy_total,predicted_energy_Wh=leg.energy,rounding_residual_m=remaining))
        # Real allocator with a synthetic saturated fleet; verify capacities and a release/regrant.
        ports=profile['charging_ports_by_station'];alloc=ChargingPortAllocator(ports)
        requests={i+1:(pid,True) for i,pid in enumerate(profile['initial_vehicle_home_ids'])}
        first=alloc.allocate(0.,.3,requests)
        check(len(first['plugged_vehicle_ids'])==6 and all(len(first['occupied'][pid])==n for pid,n in ports.items()),'Capacity mismatch')
        release=next(pid for pid in ports if sum(x[0]==pid for x in requests.values())>ports[pid]);old=first['occupied'][release][0];requests[old]=(release,False)
        second=alloc.allocate(.3,.3,requests)
        check(old not in second['plugged_vehicle_ids'] and len(second['occupied'][release])==ports[release],'Release/regrant mismatch')
        check(b._research_charging_node_authorized(m),'Active station not authorised')
        before=m.soc_Wh; flow=b.advance_parked_vehicle(m,30.,True,0.)
        check(flow['stored_Wh']>0 and near(m.soc_Wh-before,flow['stored_Wh']-flow['withdrawn_Wh']),'Charging ledger mismatch')
        check(near(b.RUN['grid_import_Wh'],flow['grid_Wh']),'Grid ledger mismatch')
        b.close_charging_session(m.id,'fixture_end');check(len(b._CHARGING_ROWS)==1 and near(b._CHARGING_ROWS[0]['energy_charged_Wh'],flow['stored_Wh']),'Charging session ledger mismatch')
        record=b.RUN['vehicle_records'][1]
        check(near(record['energy_consumed_Wh'],sum(l['energy_Wh'] for l in legs)+flow['withdrawn_Wh']) and near(record['energy_charged_Wh'],flow['stored_Wh']),'Vehicle record energy mismatch')
        # Negative controls: disallowed station, active-driving reserve, parked reserve shedding.
        m.node=dst; before=m.soc_Wh
        try: b.advance_parked_vehicle(m,1.,True,30.)
        except RuntimeError as ex: check('outside' in str(ex),'Unexpected off-station exception')
        else: raise RuntimeError('Off-station charging accepted')
        check(m.soc_Wh==before,'Off-station failure changed SOC')
        m.soc_Wh=reserve
        try: e._withdraw(m,1.)
        except RuntimeError as ex: check('BATTERY RESERVE VIOLATION' in str(ex),'Unexpected reserve exception')
        else: raise RuntimeError('Reserve violation accepted')
        check(m.soc_Wh==reserve,'Reserve failure changed SOC')
        shed=b.parked_energy_step(reserve,30.,False)
        check(shed['parked_load_shed_Wh']>0 and near(shed['soc_after_Wh'],reserve),'Reserve shedding mismatch')
        return dict(scenario=scenario,cell=cell,legs=legs,chosen_station=choice.parking_id,charging_energy_Wh=flow['stored_Wh'],grid_energy_Wh=flow['grid_Wh'],allocator_grants=6,negative_controls=3,engine_advance_called=False)
    finally:
        for n,v in saved.items():setattr(b,n,v)
