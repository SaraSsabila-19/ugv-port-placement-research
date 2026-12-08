"""Scientific terminal-record checks. Original W2 validator plus UM-specific bindings."""
from pilot_contract import *
import csv,math
from collections import Counter
import frozen_validator as old
GUARDED='86b01604443978687e8b4f01c4643f8239635cd529b3dd98d0c4ede051711f62'
REQ='01c6f428bf006f18b6d2658abb7c4cea94439540423d2360396f1508ac39be4d'
def rows(p):
    with p.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def num(v):
    n=float(v);need(math.isfinite(n),'Nonfinite value');return n
def near(a,b,tol=1e-5):return math.isclose(num(a),num(b),rel_tol=0,abs_tol=tol)
def ledger(folder,p,count,seed,index,algorithm,run_id,max_sim_s):
    s=read(folder/'run_settings.json');st=read(folder/'headless_status.json');port=read(folder/'charging_port_stats.json');wh=sha(folder/'canonical_requests.csv')
    need(st['status']=='completed' and st['error'] is None and s['run_id']==st['run_id']==run_id==folder.name,'Completion identity')
    need(s['scenario']==st['scenario']=='S4' and s['algorithm']==st['algorithm']==algorithm and s['trial_index']==st['trial_index']==index and s['configured_seeds']['TRIAL_SEED']==st['trial_seed']==seed,'Run metadata')
    need(s['scenario_config']['requests']==count and s['scenario_config']['vehicles']==12 and s['scenario_config']['initial_soc_range']==[.25,.25],'Configuration')
    need(s['execution']['mode']=='headless' and s['execution']['max_sim_s']==max_sim_s and s['execution']['velocity_log_enabled'] is False and s['execution']['flush_every_ticks']==200,'Execution bounds')
    for k,n in [('road_graph','graph'),('hotspots','hotspots'),('depot_registry','registry')]:need(s['input_files'][k]['sha256']==p[n]['sha256'],'Wrong input '+k)
    need(s['backend_source']['sha256']==sha(folder/'backend_source.py')==GUARDED and sha(folder/'requirements-freeze.txt')==REQ,'Source/environment snapshot')
    for k,v in p['operating_point']['energy_model'].items():need(s['parameters'][k]==v,'Energy parameter '+k)
    need(s['parameters']['ARRIVAL_WINDOW_S']==1800 and s['parameters']['MAX_WAIT_S']==480,'Demand parameters')
    homes=p['initial_vehicle_home_ids'];ports=p['charging_ports_by_station'];cfg=s['research_configuration']
    need(s['research_initial_vehicle_depots']==homes and s['research_active_depots']==p['role_ids'] and cfg['initial_vehicle_parking_ids']==homes and cfg['charging_ports_by_station']==port['research_charger_ports']==ports,'Home/port assignment')
    need(all(0<=num(port['charging_queue_statistics']['peak_occupancy'][k])<=v and num(port['charging_queue_statistics']['queued_vehicle_seconds'][k])>=0 for k,v in ports.items()),'Charging capacity')
    need(s['canonical_workload']=={'filename':'canonical_requests.csv','sha256':wh,'request_count':count} and (folder/'canonical_requests.sha256').read_text()==wh+'  canonical_requests.csv\n','Canonical fingerprint')
    w=rows(folder/'canonical_requests.csv');q=rows(folder/'request_results.csv');v=sorted(rows(folder/'vehicle_results.csv'),key=lambda x:int(x['vehicle_id']));su=rows(folder/'run_summary.csv');a=rows(folder/'assignment_events.csv');ch=rows(folder/'charging_events.csv');legs=rows(folder/'leg_execution_events.csv');stops=rows(folder/'passenger_events.csv')
    need(len(w)==len(q)==count and len(v)==12 and len(su)==1,'Terminal rows')
    need([int(x['request_id']) for x in w]==list(range(1,count+1)) and len({(x['pickup_node'],x['dropoff_node']) for x in w})==count and all(x['pickup_node']!=x['dropoff_node'] and 0<=num(x['arrival_time_s'])<=1800 and int(x['max_wait_s'])==480 for x in w),'Canonical rows')
    need(all(num(x['arrival_time_s'])<=num(y['arrival_time_s']) for x,y in zip(w,w[1:])),'Arrival order')
    need(sorted(int(x['request_id']) for x in q)==list(range(1,count+1)),'Request IDs')
    for x in q+v+su+a+ch:
        need(x['run_id']==run_id and x['algorithm']==algorithm and x['scenario']=='S4' and int(x['trial_seed'])==seed and int(x['trial_index'])==index,'CSV identity')
    u=su[0];duration=num(st['simulation_time_s']);need(0<duration<=max_sim_s+1e-8 and near(duration,u['simulation_duration_s']),'Duration')
    done=[];demand={int(x['request_id']):x for x in w}
    for x in q:
        c=demand[int(x['request_id'])];need(near(x['created_time_s'],c['arrival_time_s']),'Request arrival mismatch')
        flag=int(x['request_completed']);need(flag in (0,1),'Completion flag')
        if flag:
            need(x['completion_status']=='completed' and not x['failure_reason'] and int(x['maximum_wait_violation'])==0 and num(c['arrival_time_s'])-1e-5<=num(x['pickup_time_s'])<=num(c['arrival_time_s'])+480+1e-5 and num(x['pickup_time_s'])<=num(x['dropoff_time_s'])<=duration+1e-5,'Completed request timing');done.append(x)
        else:need(x['completion_status']=='uncompleted' and bool(x['failure_reason']),'Nonterminal request')
    n=len(done);need(n==int(st['completed_requests'])==int(u['completed_requests']) and int(u['uncompleted_requests'])==count-n and int(u['spawned_requests'])==count and int(u['fleet_size'])==12,'Completion totals')
    need([int(x['vehicle_id']) for x in v]==list(range(1,13)) and [x['home_depot_id'] for x in v]==homes and [x['home_depot_id'] for x in s['initial_fleet']]==homes and all(num(x['soc_Wh'])==2250 for x in s['initial_fleet']),'Fleet identity')
    for x,y in zip(v,s['initial_fleet']):
        need(int(x['home_depot_node'])==int(y['home_depot_node']) and 1800-1e-5<=num(x['minimum_SOC_Wh'])<=num(x['final_SOC_Wh'])+1e-5<=9000+2e-5,'Reserve or home node')
        need(near(2250+num(x['energy_charged_Wh'])-num(x['energy_consumed_Wh']),x['final_SOC_Wh']),'Battery conservation')
    need(sum(int(x['completed_requests']) for x in v)==n,'Vehicle completed total')
    for k in ['energy_consumed_Wh','energy_charged_Wh','total_distance_km']:
        need(near(math.fsum(num(x[k]) for x in v),u[k if k=='total_distance_km' else 'total_'+k],1e-3),'Fleet ledger '+k)
    need(near(math.fsum(num(x['energy_charged_Wh']) for x in ch),u['total_energy_charged_Wh'],1e-3) and near(1000*math.fsum(num(x['grid_energy_kWh']) for x in ch),u['total_grid_import_Wh'],1e-3),'Charge ledger')
    err=max((abs(num(x['predicted_driving_energy_Wh'])-num(x['executed_driving_energy_Wh'])) for x in legs),default=0.);need(err<=1e-5 and near(math.fsum(num(x['executed_driving_energy_Wh']) for x in legs),u['driving_Wh'],1e-3),'Leg energy ledger')
    need(all(x['run_id']==run_id for x in legs),'Event identity')
    # Require pickup and dropoff evidence for each completed passenger, not just summary counts.
    ev=Counter((int(x['request_id']),x['event'],int(x['node'])) for x in stops)
    for x in done:
        i=int(x['request_id']);c=demand[i];need(ev[i,'pickup',int(c['pickup_node'])]==ev[i,'dropoff',int(c['dropoff_node'])]==1,'Passenger stop ledger')
    return {'canonical_sha256':wh,'completed_requests':n,'unserved_requests':count-n,'minimum_soc_Wh':min(num(x['minimum_SOC_Wh']) for x in v),'duration_s':duration,'max_leg_energy_error_Wh':err,'archive_files':len(list(folder.iterdir()))}
def original_check(case,folder,j,p,sim=None,count=150,seed_index=None,seed_pool=None):
    old.ROOT=case;old.MANIFEST=case/'validation_source_expectation.json';old.EXPECTED_REQUESTS=count;old.EXPECTED_SOC=.25
    i=j['seed_index'] if seed_index is None else seed_index;seeds=pool(j['phase']) if seed_pool is None else seed_pool
    return old.validate_archive(folder,{'scenario_id':j['scenario'],'design_id':j['cell'],'trial_index':i,'trial_seed':seeds[i],'algorithm':j['algorithm']},{'trial_seeds':seeds,'designs':{j['cell']:{'sites':p['role_ids'],'ports':p['charging_ports_by_station'],'fleet':p['fleet']}}},sim=sim)
def validate(case,j,identity):
    pilot_job(j);p=profile(j);folder=case/j['scenario']/'results'/('W4-PILOT-'+j['id']);s=read(folder/'run_settings.json');need(s['network_validation']==identity,'Effective wiring identity');need(sha(case/'canonical_expected.csv')==sha(folder/'canonical_requests.csv'),'Generated/actual demand mismatch')
    need(read(case/'validation_source_expectation.json')=={'original_source_sha256':{'app.py':GUARDED}},'Validator source expectation')
    core=ledger(folder,p,150,j['seed'],j['seed_index'],j['algorithm'],folder.name,14400.);o=original_check(case,folder,j,p);need(o['completed_requests']==core['completed_requests'] and o['canonical_sha256']==core['canonical_sha256'],'W2 validator disagreement');return core
