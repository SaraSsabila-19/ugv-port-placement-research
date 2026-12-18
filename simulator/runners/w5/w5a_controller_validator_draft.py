#!/usr/bin/env python3
"""W5.05C1: terminal ledger and receipt/controller dry tests. No simulator execution.
The historical frozen validator remains a separate required check before release.
"""
import argparse, copy, csv, hashlib, json, math, os, shutil, sys, tempfile, fcntl
from collections import Counter
from pathlib import Path
import w5a_worker_draft as w
need=w.need
sha=w.sha
read=w.read
GUARDED=w.GUARDED
REQ=w.REQ
WORKER='8914edf47283a3d3e063bc7a937aa671edf09ddaf3bd19ba8984fbcbb71a3d63'
REPORTS={'UTP':'90b68be645d096f9b8cdd0254ae75b064b829614e834ebc7b357c46aa7cae781','UM':'6a93f6b1ab7fb61074c3aeffde78785be26ba21424154216ea217ea673a91017'}
def rows(p):
    with p.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def num(v):
    n=float(v);need(math.isfinite(n),'Nonfinite value');return n
def near(a,b,tol=1e-5):return math.isclose(num(a),num(b),rel_tol=0,abs_tol=tol)

def ledger(folder,p,count,seed,index,algorithm,run_id,max_sim_s,soc):
    s=read(folder/'run_settings.json');st=read(folder/'headless_status.json');port=read(folder/'charging_port_stats.json');wh=sha(folder/'canonical_requests.csv')
    need(st['status']=='completed' and st['error'] is None and s['run_id']==st['run_id']==run_id==folder.name,'Completion identity')
    need(s['scenario']==st['scenario']=='S4' and s['algorithm']==st['algorithm']==algorithm and s['trial_index']==st['trial_index']==index and s['configured_seeds']['TRIAL_SEED']==st['trial_seed']==seed,'Run metadata')
    need(s['scenario_config']['requests']==count and s['scenario_config']['vehicles']==12 and s['scenario_config']['initial_soc_range']==[soc,soc],'Configuration')
    need(s['execution']['mode']=='headless' and s['execution']['max_sim_s']==max_sim_s and s['execution']['velocity_log_enabled'] is False and s['execution']['flush_every_ticks']==200,'Execution bounds')
    for k,n in p['input_mapping']:need(s['input_files'][k]['sha256']==p[n]['sha256'],'Wrong input '+k)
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
    need([int(x['vehicle_id']) for x in v]==list(range(1,13)) and [x['home_depot_id'] for x in v]==homes and [x['home_depot_id'] for x in s['initial_fleet']]==homes and all(num(x['soc_Wh'])==9000*soc for x in s['initial_fleet']),'Fleet identity')
    for x,y in zip(v,s['initial_fleet']):
        need(int(x['home_depot_node'])==int(y['home_depot_node']) and 1800-1e-5<=num(x['minimum_SOC_Wh'])<=num(x['final_SOC_Wh'])+1e-5<=9000+2e-5,'Reserve or home node')
        need(near(9000*soc+num(x['energy_charged_Wh'])-num(x['energy_consumed_Wh']),x['final_SOC_Wh']),'Battery conservation')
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

def validate_terminal(folder,binding,prepared,identity):
    """Prepared metadata must come from the guarded reset prefix in the same job.
    This core is not the final release validator; historical parity is pending.
    """
    j=binding['job']; s=read(folder/'run_settings.json'); expected=prepared['settings']
    need(folder.name==j['id'] and s['network_validation']==identity,'Execution identity')
    need(identity['job']==j and identity['canonical_sha256']==binding['canonical_sha256'] and identity['pilot_only'] is True and identity['confirmatory_authorised'] is False,'Identity scope')
    need(sha(folder/'canonical_requests.csv')==binding['canonical_sha256'] and (folder/'canonical_requests.csv').read_bytes()==prepared['canonical'],'Actual canonical mismatch')
    for k in ('scenario_config','configured_seeds','research_configuration','research_initial_vehicle_depots','research_active_depots','parameters','input_files','backend_source','environment'):
        need(s[k]==expected[k],'Prepared metadata drift: '+k)
    need(s['initial_fleet']==prepared['fleet'],'Prepared fleet drift')
    p={'role_ids':j['roles'],'initial_vehicle_home_ids':[r for r,n in zip(j['roles'],j['fleet']) for _ in range(n)],'charging_ports_by_station':dict(zip(j['roles'],j['ports'])),'operating_point':{'energy_model':expected['parameters']},'input_mapping':[('road_graph','graph'),('hotspots','hotspots')]}
    if j['network']=='UM':p['input_mapping'].append(('depot_registry','registry'))
    for k,n in p['input_mapping']:p[n]=expected['input_files'][k]
    for path in folder.iterdir():need(path.is_file() and not path.is_symlink(),'Nonregular archive member')
    return ledger(folder,p,j['requests'],j['seed'],j['seed_index'],j['algorithm'],j['id'],14400.,j['soc'])

def manifest(path):
    need(path.is_dir() and not path.is_symlink(),'Invalid directory')
    result={}
    for p in sorted(path.rglob('*')):
        need(not p.is_symlink() and (p.is_file() or p.is_dir()),'Nonregular member')
        if p.is_file() and p.relative_to(path).as_posix()!='controller_receipt.json':result[p.relative_to(path).as_posix()]=sha(p)
    return result

def receipt(path,job,plan_hash):
    return {'kind':'W5A_DRY_TEST_RECEIPT','job':job,'plan_sha256':plan_hash,'pilot_only':True,'experimental_completion':False,'files':manifest(path)}

def prefix(root,jobs,plan_hash):
    need(not list((root/'attempts').iterdir()),'Unresolved attempt; no automatic retry')
    dirs=sorted((root/'commits').iterdir());need(len(dirs)<=len(jobs),'Too many commits')
    for d,j in zip(dirs,jobs):
        need(d.name==j['id'] and d.is_dir() and not d.is_symlink(),'Noncontiguous commit prefix')
        need(read(d/'controller_receipt.json')==receipt(d,j,plan_hash),'Receipt or committed content drift')
    return len(dirs)

def durable(path,value):
    with path.open('xb') as f:f.write(w.canon(value)+b'\n');f.flush();os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def blocked(*args,**kw):raise RuntimeError('W5A execution blocked: full validator, benchmark and separately approved release required')

def rejected(fn,label):
    try:fn()
    except (RuntimeError, ValueError, KeyError, FileNotFoundError):return label
    raise RuntimeError('Negative control accepted: '+label)

def table(path,data,fields=None):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields or list(data[0]));writer.writeheader();writer.writerows(data)

def put(path,data):path.write_text(json.dumps(data,allow_nan=False))

def synthetic(root,j):
    """Synthetic archive, not an actual W5 workload or experimental output."""
    folder=root/j['id'];folder.mkdir(); count=j['requests']; soc=9000*j['soc']; homes=[r for r,n in zip(j['roles'],j['fleet']) for _ in range(n)];ports=dict(zip(j['roles'],j['ports']))
    ident=dict(run_id=j['id'],scenario='S4',algorithm=j['algorithm'],trial_seed=j['seed'],trial_index=j['seed_index'])
    (folder/'backend_source.py').write_bytes(b'synthetic backend');(folder/'requirements-freeze.txt').write_bytes(b'synthetic environment')
    workload=[dict(request_id=i,pickup_node=1000+i,dropoff_node=2000+i,arrival_time_s=i,max_wait_s=480) for i in range(1,count+1)]
    table(folder/'canonical_requests.csv',workload);data=(folder/'canonical_requests.csv').read_bytes();h=w.digest(data);(folder/'canonical_requests.sha256').write_text(h+'  canonical_requests.csv\n')
    binding={'job':j,'canonical_sha256':h};identity={'job':j,'canonical_sha256':h,'pilot_only':True,'confirmatory_authorised':False}
    initial=[dict(vehicle_id=i,home_depot_id=r,home_depot_node=100+int(j['roles'].index(r)),node=100+int(j['roles'].index(r)),soc_Wh=soc) for i,r in enumerate(homes,1)]
    settings=dict(run_id=j['id'],scenario='S4',algorithm=j['algorithm'],trial_index=j['seed_index'],configured_seeds={'TRIAL_SEED':j['seed']},scenario_config={'requests':count,'vehicles':12,'initial_soc_range':[j['soc']]*2},execution={'mode':'headless','max_sim_s':14400.,'velocity_log_enabled':False,'flush_every_ticks':200},input_files={k:{'sha256':w.digest(k.encode())} for k in ['road_graph','hotspots']+(['depot_registry'] if j['network']=='UM' else [])},backend_source={'sha256':sha(folder/'backend_source.py')},environment={'package_snapshot':{'sha256':sha(folder/'requirements-freeze.txt')}},parameters={'ARRIVAL_WINDOW_S':1800,'MAX_WAIT_S':480},research_initial_vehicle_depots=homes,research_active_depots=j['roles'],research_configuration={'initial_vehicle_parking_ids':homes,'charging_ports_by_station':ports},canonical_workload={'filename':'canonical_requests.csv','sha256':h,'request_count':count},initial_fleet=initial,network_validation=identity)
    put(folder/'run_settings.json',settings);put(folder/'headless_status.json',dict(ident,status='completed',error=None,simulation_time_s=1800,completed_requests=1));put(folder/'charging_port_stats.json',{'research_charger_ports':ports,'charging_queue_statistics':{'peak_occupancy':ports,'queued_vehicle_seconds':dict.fromkeys(ports,0)}})
    requests=[dict(ident,request_id=i,created_time_s=i,request_completed=int(i==1),completion_status='completed' if i==1 else 'uncompleted',failure_reason='' if i==1 else 'fixture_unserved',maximum_wait_violation=0,pickup_time_s=2 if i==1 else '',dropoff_time_s=3 if i==1 else '') for i in range(1,count+1)]
    table(folder/'request_results.csv',requests)
    vehicles=[dict(ident,vehicle_id=x['vehicle_id'],home_depot_id=x['home_depot_id'],home_depot_node=x['home_depot_node'],minimum_SOC_Wh=soc-10 if x['vehicle_id']==1 else soc,final_SOC_Wh=soc-5 if x['vehicle_id']==1 else soc,energy_charged_Wh=5 if x['vehicle_id']==1 else 0,energy_consumed_Wh=10 if x['vehicle_id']==1 else 0,total_distance_km=1 if x['vehicle_id']==1 else 0,completed_requests=int(x['vehicle_id']==1)) for x in initial]
    table(folder/'vehicle_results.csv',vehicles);table(folder/'run_summary.csv',[dict(ident,simulation_duration_s=1800,completed_requests=1,uncompleted_requests=count-1,spawned_requests=count,fleet_size=12,total_energy_consumed_Wh=10,total_energy_charged_Wh=5,total_distance_km=1,total_grid_import_Wh=7,driving_Wh=10)])
    table(folder/'assignment_events.csv',[ident]);table(folder/'charging_events.csv',[dict(ident,energy_charged_Wh=5,grid_energy_kWh=.007)]);table(folder/'leg_execution_events.csv',[dict(run_id=j['id'],predicted_driving_energy_Wh=10,executed_driving_energy_Wh=10)]);table(folder/'passenger_events.csv',[dict(request_id=1,event='pickup',node=1001),dict(request_id=1,event='dropoff',node=2001)])
    return folder,binding,{'settings':copy.deepcopy(settings),'fleet':initial,'canonical':data},identity

def selftest(root,c):
    global GUARDED,REQ
    passed=[];neg=[]
    for n in w.ROLES:
        for regime in w.REGIMES:
            j=next(b['job'] for b in c['job_bindings'] if b['job']['network']==n and b['job']['regime']==regime)
            f,b,p,i=synthetic(root,j)
            old=(GUARDED,REQ)
            # Test synthetic bytes only; production hashes remain pinned outside this fixture.
            GUARDED,REQ=sha(f/'backend_source.py'),sha(f/'requirements-freeze.txt')
            try:
                fn=lambda:validate_terminal(f,b,p,i)
                need(fn()['completed_requests']==1,'Synthetic endpoint mismatch');passed.append(j['id'])
                for filename,mut,label in [
                    ('run_settings.json',lambda x:x['scenario_config'].__setitem__('initial_soc_range',[0,0]),'wrong_soc'),
                    ('run_settings.json',lambda x:x['configured_seeds'].__setitem__('TRIAL_SEED',0),'wrong_seed'),
                    ('headless_status.json',lambda x:x.__setitem__('status','timeout'),'timeout'),
                    ('charging_port_stats.json',lambda x:x['charging_queue_statistics']['peak_occupancy'].__setitem__(j['roles'][0],99),'port_overflow'),
                    ('run_settings.json',lambda x:x['initial_fleet'][0].__setitem__('soc_Wh',0),'wrong_initial_energy'),
                ]:
                    file=f/filename;raw=file.read_bytes();obj=read(file);mut(obj);put(file,obj);neg.append(rejected(fn,label));file.write_bytes(raw)
                for filename,field,value,label in [('vehicle_results.csv','final_SOC_Wh',1799,'reserve'),('vehicle_results.csv','energy_consumed_Wh',99,'battery_balance'),('charging_events.csv','grid_energy_kWh',.2,'grid_balance'),('request_results.csv','request_completed',2,'completion_flag'),('leg_execution_events.csv','executed_driving_energy_Wh',12,'leg_energy'),('passenger_events.csv','node',999,'stop_evidence')]:
                    file=f/filename;raw=file.read_bytes();data=rows(file);data[0][field]=value;table(file,data);neg.append(rejected(fn,label));file.write_bytes(raw)
                file=f/'canonical_requests.csv';raw=file.read_bytes();file.write_bytes(raw+b'\n');neg.append(rejected(fn,'canonical_drift'));file.write_bytes(raw)
                need(fn()['completed_requests']==1,'Fixture restore mismatch')
            finally:GUARDED,REQ=old
    control=root/'controller';control.mkdir();(control/'attempts').mkdir();(control/'commits').mkdir();jobs=[b['job'] for b in c['job_bindings']];ph=w.digest(w.canon(jobs));ctl=[]
    need(prefix(control,jobs,ph)==0,'Empty prefix');ctl.append('empty_prefix')
    attempt=control/'attempts'/'fixture';attempt.mkdir();ctl.append(rejected(lambda:prefix(control,jobs,ph),'unresolved_attempt'));(attempt/'data').write_text('synthetic');durable(attempt/'controller_receipt.json',receipt(attempt,jobs[0],ph));dest=control/'commits'/jobs[0]['id'];attempt.rename(dest);need(prefix(control,jobs,ph)==1,'Commit prefix');ctl.append('valid_prefix')
    (dest/'data').write_text('changed');ctl.append(rejected(lambda:prefix(control,jobs,ph),'tampered_commit'));(dest/'data').write_text('synthetic');need(prefix(control,jobs,ph)==1,'Restored prefix')
    gap=control/'commits'/jobs[2]['id'];gap.mkdir();ctl.append(rejected(lambda:prefix(control,jobs,ph),'prefix_gap'));gap.rmdir()
    with (control/'controller.lock').open('xb') as a,(control/'controller.lock').open('rb') as b:
        fcntl.flock(a,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:fcntl.flock(b,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:ctl.append('concurrent_lock_rejected')
        else:raise RuntimeError('Concurrent lock accepted')
    ctl.append(rejected(blocked,'execution_blocked'))
    return {'synthetic_archives_passed':passed,'archive_negative_controls_rejected':neg,'controller_checks':ctl,'experimental_simulations_executed':0,'execution_authorised':False}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--contract',type=Path,required=True);ap.add_argument('--preparation',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    need(sha(Path(w.__file__))==WORKER,'Worker hash mismatch');c=w.read_contract(a.contract);a.output.mkdir();need(shutil.disk_usage(a.output).free>=c['disk_reserve_bytes'],'Disk reserve')
    for n,h in REPORTS.items():
        path=a.preparation/n/'worker_preparation_report.json';need(sha(path)==h,'Preparation report fingerprint');r=read(path);expected=[b for b in c['job_bindings'] if b['job']['network']==n];need(r['jobs_prepared']==72 and r['execution_authorised'] is False and r['engine_steps_executed']==0 and r['pilot_simulations_executed']==0,'Preparation scope')
        need([(x['job_id'],x['canonical_sha256']) for x in r['records']]==[(b['job']['id'],b['canonical_sha256']) for b in expected],'Prepared identity mismatch')
    report=selftest(a.output,c);report['status']='W5_05C1_DRAFT_VALIDATOR_DRY_TESTS_PASS_EXECUTION_BLOCKED';durable(a.output/'dry_test_report.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
