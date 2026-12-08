"""One manually specified request, bounded engine ticks, no campaign/reset/scheduler."""
import ast, csv, copy, math, hashlib, tempfile
from collections import deque
from pathlib import Path
from types import MethodType

METHODS=('advance','dispatch','step')

def check(ok,msg):
    if not ok: raise RuntimeError(msg)

def near(a,b):
    return math.isclose(a,b,rel_tol=0,abs_tol=1e-5)

def extract_methods(raw):
    tree=ast.parse(raw)
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='SharedRideEngine')
    methods={n.name:n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in METHODS}
    check(set(methods)==set(METHODS),'Frozen engine method set mismatch')
    return {name:compile(ast.Module(body=[n],type_ignores=[]),f'<frozen engine {name}>','exec') for name,n in methods.items()}

def run_engine_fixture(b,profile,scenario,cell,algorithm,raw):
    # Only a fresh engine instance receives the frozen methods. The class and all
    # headless/reset/scheduler guards stay in place. No generated demand or run ID.
    names=('RUN','movers','exec_q','serving','phase','mover_velocity','requests_waiting','requests_inflight','canonical_queue','tick','TRIAL_SEED','ASSIGNMENT_METHOD','fulfilled_requests','spawned_requests_total','total_travel_time','total_energy_consumed','total_idle_time','total_charging_cost','assignment_runtime_ms','dispatch_runtime_ms','_CHARGING_SESSIONS','_CHARGING_ROWS','_SHARED_RIDE_ENGINE')
    saved={n:getattr(b,n) for n in names}
    try:
        with tempfile.TemporaryDirectory(prefix='bounded_engine_',dir=Path.cwd()) as tmp:
            folder=Path(tmp); check(not (Path.cwd()/'results').exists(),'Unexpected campaign results')
            b.RUN=copy.deepcopy(saved['RUN'])
            b.RUN.update(run_id='R18.12-TECHNICAL-FIXTURE',algo=algorithm,trial_seed=101,trial_index=0,canonical_mode=True,workload_size=1,workload_released=0,request_records={},vehicle_records={},req_seq={},req_seq_counter=0,vehicle_assigned={},vehicle_completed={},assignment_event_counter=0,charging_event_counter=0,grid_import_Wh=0.,assignment_csv_path=str(folder/'assignment.csv'),request_csv_path=str(folder/'request.csv'))
            for filename,fields in [('assignment.csv',b.ASSIGNMENT_EVENT_FIELDS),('request.csv',b.REQUEST_RESULT_FIELDS)]:
                with (folder/filename).open('x',newline='') as f: csv.DictWriter(f,fieldnames=fields).writeheader()
            b.tick=0;b.TRIAL_SEED=101;b.ASSIGNMENT_METHOD=algorithm
            b.fulfilled_requests=b.spawned_requests_total=0
            b.total_travel_time=b.total_energy_consumed=b.total_idle_time=b.total_charging_cost=0.
            b.assignment_runtime_ms=[];b.dispatch_runtime_ms=[];b._CHARGING_SESSIONS={};b._CHARGING_ROWS=[]
            b.movers={};b.exec_q={};b.serving={};b.phase={};b.mover_velocity={};b.requests_waiting={};b.requests_inflight={}
            rows=b.get_depot_allocation(12)
            for vid,row in enumerate(rows,1):
                node=int(row['node']);g=b.G.nodes[node]
                b.movers[vid]=b.Mover(id=vid,lon=g['x'],lat=g['y'],node=node,home_depot_node=node,home_depot_id=str(row['parking_id']),soc_Wh=2250.,speed_kph=0.,status='idle')
                b.exec_q[vid]=deque();b.serving[vid]=None;b.phase[vid]='idle';b.mover_velocity[vid]=0.
            b.initialise_vehicle_records()
            # Fixed pair already exercised in R18.11, not a random experimental workload.
            pickup,drop=475484761,5738067756
            check(b.G.has_node(pickup) and b.G.has_node(drop) and pickup!=drop,'Fixture OD missing')
            a,z=b.G.nodes[pickup],b.G.nodes[drop]
            b.canonical_queue=deque([b.RideReq(id=1,pickup_lon=a['x'],pickup_lat=a['y'],drop_lon=z['x'],drop_lat=z['y'],pickup_node=pickup,drop_node=drop,created_time_s=0.,max_wait_s=int(b.MAX_WAIT_S))])
            engine=b.SharedRideEngine(b);b._SHARED_RIDE_ENGINE=engine;engine.record_velocity=False
            for name,code in extract_methods(raw).items():
                local={};exec(code,vars(b),local);setattr(engine,name,MethodType(local[name],engine))
            # Explicit bounded test loop; never use run_headless, reset, server or scheduler.
            max_ticks=4000;peak_grants=0;completed=False
            for _ in range(max_ticks):
                check(b.RUN['run_id']=='R18.12-TECHNICAL-FIXTURE' and len(b.movers)==12 and b.RUN['workload_size']==1,'Fixture scope escaped')
                engine.step()
                peak_grants=max(peak_grants,len(engine.research_plugged_vehicle_ids))
                check(len(engine.research_plugged_vehicle_ids)<=6,'Total port limit exceeded')
                if b.fulfilled_requests==1 and all(st.leg is None for st in engine.states.values()) and all(not m.planned_stops and not m.passengers_onboard and b._research_charging_node_authorized(m) for m in b.movers.values()):
                    completed=True;break
            check(completed,'Bounded fixture did not complete and settle')
            check(b.spawned_requests_total==b.RUN['workload_released']==b.fulfilled_requests==1 and not b.requests_waiting and not b.requests_inflight and not b.canonical_queue,'Request lifecycle mismatch')
            row=b.RUN['request_records'][1];check(row['request_completed']==1 and row['maximum_wait_violation']==0 and row['completion_status']=='completed','Request completion mismatch')
            check([x['event'] for x in engine.stop_events]==['pickup','dropoff'],'Stop sequence mismatch')
            check([x['node'] for x in engine.stop_events]==[pickup,drop] and all(x['speed_m_s']==0 for x in engine.stop_events),'Stop location/speed mismatch')
            check(sum(x['total_matches'] for x in engine.dispatch_invocation_events)==1,'Assignment count mismatch')
            legs=engine.leg_execution_events;check(len(legs)>=2,'Missing executed leg evidence')
            check(all(near(x['predicted_driving_energy_Wh'],x['executed_driving_energy_Wh']) and near(x['predicted_duration_s'],x['executed_duration_s']) for x in legs),'Executed leg prediction mismatch')
            check(near(sum(x['executed_driving_energy_Wh'] for x in legs),engine.driving_Wh),'Driving ledger mismatch')
            reserve=b.BATTERY_CAPACITY_WH*b.BATTERY_RESERVE_FRACTION
            for vid,m in b.movers.items():
                v=b.RUN['vehicle_records'][vid];check(v['minimum_SOC_Wh']>=reserve-1e-6,'Reserve violated');check(near(2250.-v['energy_consumed_Wh']+v['energy_charged_Wh'],m.soc_Wh),'Battery conservation mismatch')
                b.close_charging_session(vid,'fixture_end')
            records=list(b.RUN['vehicle_records'].values());check(near(sum(v['energy_consumed_Wh'] for v in records),b.total_energy_consumed),'Fleet consumption mismatch')
            check(near(sum(v['energy_charged_Wh'] for v in records),sum(x['energy_charged_Wh'] for x in b._CHARGING_ROWS)),'Charging battery ledger mismatch')
            check(near(b.RUN['grid_import_Wh'],1000*sum(x['grid_energy_kWh'] for x in b._CHARGING_ROWS)),'Charging grid ledger mismatch')
            for filename in ('assignment.csv','request.csv'):
                with (folder/filename).open(newline='') as f: logged=list(csv.DictReader(f))
                check(len(logged)==1 and logged[0]['request_id']=='1' and logged[0]['run_id']=='R18.12-TECHNICAL-FIXTURE','Fixture CSV mismatch')
            check(not (Path.cwd()/'results').exists(),'Unexpected campaign results')
            return dict(scenario=scenario,cell=cell,algorithm=algorithm,ticks=b.tick,max_ticks=max_ticks,manual_requests=1,completed=1,assigned_vehicle=row['vehicle_id'],pickup_time_s=row['pickup_time_s'],dropoff_time_s=row['dropoff_time_s'],peak_grants=peak_grants,minimum_soc_Wh=min(v['minimum_SOC_Wh'] for v in records),leg_count=len(legs),max_leg_energy_error_Wh=max(abs(x['driving_energy_error_Wh']) for x in legs),driving_Wh=engine.driving_Wh,dwell_Wh=engine.dwell_Wh,grid_Wh=b.RUN['grid_import_Wh'],battery_charged_Wh=sum(v['energy_charged_Wh'] for v in records),assignment_csv_rows=1,request_csv_rows=1,settled=True)
    finally:
        for n,v in saved.items():setattr(b,n,v)
