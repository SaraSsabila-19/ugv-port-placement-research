"""Post-confirmatory descriptive analysis. No simulator import or execution."""
import argparse, ast, csv, fcntl, functools, hashlib, json, math, statistics, io
from collections import Counter, defaultdict
from pathlib import Path
import networkx as nx
from audit_raw_endpoints import need,sha,read,rows,endpoints
H=Path(__file__).resolve().parent
ROLES=('UM:P05','UM:P02','UM:P01')
APP='2bd9209e6c71249d45aef4984566b5df9c2756ced7882990eb08fbc2a4842705'
PARAMS='UGV_G UGV_C_RR UGV_RHO UGV_C_D UGV_A UGV_ROTATIONAL_MASS_FACTOR UGV_ACCEL_MAX UGV_V_MAX UGV_T_MOTOR_MAX UGV_GEAR_RATIO UGV_WHEEL_RADIUS UGV_GEAR_EFFICIENCY UGV_ETA UGV_MOTOR_SHAFT_POWER_W UGV_BRAKE_MAX UGV_EMPTY_MASS_KG DT_S BOARDING_DWELL_S'.split()
FUNCS={'_motion_static_data','calculate_motion_step','calculate_stop_motion_step','estimate_direct_pickup_completion_s'}
def num(v):
    x=float(v);need(math.isfinite(x),'Nonfinite numeric field');return x

def near(a,b,tol=1e-5):return abs(num(a)-num(b))<=tol

def access(source,app):
    b=read(H/'inputs/BASELINE.json');need(sha(app)==APP,'Original backend fingerprint')
    raw={}
    for name in ('graph','registry'):
        spec=b['original_source'][name];p=source/spec['path'];need(sha(p)==spec['sha256'],'Original input fingerprint '+name);raw[name]=p
    # Original pure motion and pickup estimator only, no application import.
    tree=ast.parse(app.read_text());ns={'math':math,'lru_cache':functools.lru_cache}
    names=set(PARAMS)|{'SPEED_KPH','CAMPUS_OPERATING_SPEED_CAP_KPH'}
    for n in tree.body:
        if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in names:
            # These frozen assignments are arithmetic constants only.
            need(all(isinstance(k,(ast.Constant,ast.Name,ast.Load,ast.BinOp,ast.Div,ast.UnaryOp,ast.USub)) for k in ast.walk(n.value)),'Unexpected parameter expression')
            ns[n.targets[0].id]=eval(compile(ast.Expression(n.value),'<frozen constant>','eval'),{'__builtins__':{}},ns)
    need(set(PARAMS)<=ns.keys() and ns['UGV_V_MAX']==22/3.6 and ns['BOARDING_DWELL_S']==10 and ns['DT_S']==.3,'Motion settings')
    funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in FUNCS];need({n.name for n in funcs}==FUNCS,'Frozen pure function set')
    g=nx.read_graphml(raw['graph'],node_type=int,force_multigraph=True);need(g.is_directed() and (len(g),g.number_of_edges())==(331,717),'Graph dimensions')
    for _,_,_,d in g.edges(keys=True,data=True):d['length']=num(d['length']);need(d['length']>0,'Invalid length')
    ns['safe_edge_data']=lambda u,v:min(g[u][v].items(),key=lambda x:(x[1]['length'],type(x[0]).__name__,str(x[0])))[1]
    exec(compile(ast.Module(body=funcs,type_ignores=[]),'<frozen pure motion functions>','exec'),ns)
    dep={('UM:'+x['parking_id']):int(x['node']) for x in read(raw['registry'])};nodes=set()
    for scenario,spec in b['candidate_inputs'].items():
        p=H/'inputs'/Path(spec['path']).name;need(sha(p)==spec['sha256'],'Hotspot drift');r=rows(p);need(len(r)==243,'Hotspot row count');n={int(x['node']) for x in r if num(x['demand_weight'])>0};need(len(n)==179,'Demand node count');need(not nodes or n==nodes,'Scenario support differs');nodes=n
    lookup={};table=[]
    for role in ROLES:
        ds,paths=nx.single_source_dijkstra(g,dep[role],weight='length');back=nx.single_source_dijkstra_path_length(g.reverse(copy=False),dep[role],weight='length');need(nodes<=ds.keys() and nodes<=back.keys(),'Unreachable demand node')
        for n in sorted(nodes):
            t=ns['estimate_direct_pickup_completion_s'](paths[n]);need(math.isfinite(t) and t>=10,'Pickup time')
            lookup[role,n]=t;table.append({'role':role,'depot_node':dep[role],'pickup_node':n,'outbound_m':ds[n],'return_m':back[n],'pickup_completion_s':t,'within_480s':int(t<=480)})
    need(near(lookup['UM:P05',475484761],133.17652041083596,1e-8),'Known pickup fixture mismatch')
    return lookup,table,{k:ns[k] for k in PARAMS}

def stage(x):
    if x['request_completed']=='1':return 'completed'
    if x['failure_reason'] in ('pickup_deadline_exceeded','pickup_expired') and not x['pickup_time_s']:
        return 'expired_after_assignment' if x['assigned_time_s'] else 'expired_while_waiting'
    return 'other_uncompleted'

def extract(folder,look,params,count=150):
    s=read(folder/'run_settings.json');need(all(s['parameters'][k]==v for k,v in params.items()),'Motion parameter drift')
    need(tuple(s['research_active_depots'])==ROLES,'Active role order')
    q=rows(folder/'request_results.csv');w=rows(folder/'canonical_requests.csv');v=rows(folder/'vehicle_results.csv');ss=rows(folder/'run_summary.csv');need(len(q)==len(w)==count and len(v)==12 and len(ss)==1,'Ledger dimensions');su=ss[0]
    ids={int(x['request_id']):x for x in w};need(set(ids)==set(range(1,count+1)) and sorted(int(x['request_id']) for x in q)==list(range(1,count+1)),'Request IDs')
    need(sorted(int(x['vehicle_id']) for x in v)==list(range(1,13)),'Vehicle IDs')
    for x in q+v:
        need(all(x[k]==su[k] for k in ('run_id','scenario','trial_seed','trial_index','algorithm')),'Run identity')
    dur=num(su['simulation_duration_s']);need(0<dur<=14400 and near(dur,read(folder/'headless_status.json')['simulation_time_s']),'Duration')
    c=Counter();fail=Counter();cohort=Counter();role_counts=Counter();served=Counter()
    for x in q:
        z=ids[int(x['request_id'])];a=num(z['arrival_time_s']);need(0<=a<=1800 and int(z['max_wait_s'])==480 and near(a,x['created_time_s']),'Arrival/deadline')
        need(x['request_completed'] in ('0','1'),'Completion flag');done=x['request_completed']=='1';st=stage(x);c[st]+=1
        if done:
            need(x['completion_status']=='completed' and not x['failure_reason'] and a-1e-5<=num(x['pickup_time_s'])<=a+480+1e-5 and num(x['pickup_time_s'])<=num(x['dropoff_time_s'])<=dur+1e-5,'Completed timing');served[int(x['vehicle_id'])]+=1
        else:
            need(x['completion_status']=='uncompleted' and bool(x['failure_reason']),'Failure status');fail[x['failure_reason']]+=1
        n=int(z['pickup_node']);tt={r:look[r,n] for r in ROLES};feas=min(tt.values())<=480;c['feasible']+=feas;c['infeasible']+=not feas;c['feasible_unserved']+=feas and not done;c['infeasible_unserved']+=not feas and not done
        k=min(2,int(a//600));cohort[k,'requests']+=1;cohort[k,'unserved']+=not done
        for r,t in tt.items():
            role_counts[r,'within']+=t<=480;role_counts[r,'within_unserved']+=t<=480 and not done
    n=c['completed'];need(n==int(su['completed_requests']) and count-n==int(su['uncompleted_requests']) and count==int(su['spawned_requests']),'Summary counts')
    for k in ('expired_while_waiting','expired_after_assignment','other_uncompleted'):need(c[k]==int(su[k+'_requests']),'Failure summary '+k)
    for k,field in [('feasible','direct_depot_feasible_requests'),('infeasible','direct_depot_infeasible_requests'),('feasible_unserved','direct_depot_feasible_uncompleted_requests'),('infeasible_unserved','direct_depot_infeasible_uncompleted_requests')]:need(c[k]==int(su[field]),'Static accessibility mismatch '+k)
    groups=defaultdict(list)
    for x in v:
        i=int(x['vehicle_id']);need(served[i]==int(x['completed_requests']),'Vehicle passenger count');need(x['home_depot_id'] in ROLES,'Home role');groups[x['home_depot_id']].append(x)
    need(set(groups)==set(ROLES),'Missing role')
    shut=math.fsum(num(x['low_energy_shutdown_time_s']) for x in v);need(near(shut,su['total_low_energy_shutdown_time_s'],1e-3),'Shutdown ledger')
    for k in ['driving_time_s','charging_time_s','low_energy_shutdown_time_s']:
        need(all(0<=num(x[k])<=dur+1e-4 for x in v),'Vehicle time bounds '+k)
    d={'completed':n,'unserved':count-n,'duration_s':dur,'completed_per_vehicle':n/12,'completed_per_fleet_hour':3600*n/dur,'completed_per_vehicle_hour':300*n/dur,'zero_service_vehicles':sum(served[i]==0 for i in range(1,13)), 'min_vehicle_completed':min(served[i] for i in range(1,13)),'max_vehicle_completed':max(served[i] for i in range(1,13)), 'shutdown_vehicle_s':shut,'shutdown_share_vehicle_time':shut/(12*dur),'driving_vehicle_s':math.fsum(num(x['driving_time_s']) for x in v),'charging_vehicle_s':math.fsum(num(x['charging_time_s']) for x in v),'expired_while_waiting':c['expired_while_waiting'],'expired_after_assignment':c['expired_after_assignment'],'other_uncompleted':c['other_uncompleted'],'direct_feasible':c['feasible'],'direct_infeasible':c['infeasible'],'direct_feasible_unserved':c['feasible_unserved'],'direct_infeasible_unserved':c['infeasible_unserved']}
    for i in range(3):
        for k in ('requests','unserved'):d[f'arrival_{i*10}_{(i+1)*10}min_{k}']=cohort[i,k]
    rr=[]
    for r in ROLES:
        a=groups[r];rr.append({'role':r,'vehicles':len(a),'completed':sum(int(x['completed_requests']) for x in a),'shutdown_vehicle_s':math.fsum(num(x['low_energy_shutdown_time_s']) for x in a),'driving_vehicle_s':math.fsum(num(x['driving_time_s']) for x in a),'charging_vehicle_s':math.fsum(num(x['charging_time_s']) for x in a),'pickup_within_480s':role_counts[r,'within'],'unserved_within_480s':role_counts[r,'within_unserved']})
    return d,rr,fail

def writecsv(p,r):
    need(bool(r),'Empty table')
    with p.open('x',newline='') as f:w=csv.DictWriter(f,fieldnames=list(r[0]));w.writeheader();w.writerows(r)

def run(root,source,app,out):
    need(not out.exists() and not out.is_relative_to(root) and not out.is_relative_to(source) and not out.is_relative_to(H),'Unsafe output')
    ref=read(H/'offline_audit.json');completion=read(H/'completion_frozen.json');release=read(H/'CONFIRM_RELEASE.json');need(sha(H/'completion_frozen.json')==ref['completion_sha256'] and sha(H/'CONFIRM_RELEASE.json')==ref['release_sha256'],'Frozen references')
    ep=H/'inputs/w4_job_endpoints.csv';need(sha(ep)=='3a45ff9834b481b36b330a9057cb0e8b2d86d90de6c2df9e81ebf90a06535c9f','Endpoint export drift');expected={x['job_id']:x for x in rows(ep)};need(len(expected)==3072,'Endpoint count')
    look,access_rows,params=access(source,app);data=[];roles=[];failures=Counter();hash_count=0
    with (root/'controller.lock').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        need(sha(root/'confirmatory_report.json')==ref['completion_sha256'] and not list((root/'attempts').iterdir()),'Completion state');plan=read(root/'plan.json');ph=sha(root/'plan.json');jobs=release['jobs'];need(plan['jobs']==jobs and plan['release_sha256']==ref['release_sha256'] and plan['approval_sha256']==completion['approval_sha256'] and plan['pilot_only'] is False,'Plan drift')
        dirs=sorted((root/'commits').iterdir());need(len(dirs)==len(jobs)==3072,'Job set')
        for d,j in zip(dirs,jobs):
            jid=j['id'];need(d.name==jid and d.is_dir() and not d.is_symlink(),'Job path');rp=d/'controller_receipt.json';rh=sha(rp);need(rh==completion['receipt_sha256'][jid]==expected[jid]['receipt_sha256'],'Receipt drift');rec=read(rp);need(rec['kind']=='W4_CONFIRMATORY_COMPLETION' and rec['job']==j and rec['plan_sha256']==ph and rec['pilot_only'] is False and rec['confirmatory_completion'] is True,'Receipt identity')
            found={}
            for f in d.rglob('*'):
                need(not f.is_symlink() and (f.is_dir() or f.is_file()),'Unexpected payload')
                if f.is_file() and f!=rp:found[f.relative_to(d).as_posix()]=sha(f)
            need(found==rec['files'],'Payload drift '+jid);hash_count+=len(found)
            folder=d/j['scenario']/'results'/('W4-CONFIRMATORY-'+jid);need(sha(folder/'canonical_requests.csv')==expected[jid]['canonical_sha256'],'Canonical workload');n=endpoints(rows(folder/'request_results.csv'),j,folder.name);m,rr,ff=extract(folder,look,params);need(n==m['completed']==int(expected[jid]['completed_requests']) and m['unserved']==int(expected[jid]['unserved_requests']),'Endpoint mismatch')
            meta={k:expected[jid][k] for k in ('job_id','seed_index','seed','scenario','cell','algorithm')};data.append({**meta,**m});roles.extend({**meta,**x} for x in rr)
            for k,v in ff.items():failures[j['scenario'],j['cell'],j['algorithm'],k]+=v
            if len(data)%256==0:print(f'Verified {len(data)}/3072',flush=True)
    need(hash_count==110592 and sum(x['completed'] for x in data)==232160 and sum(x['unserved'] for x in data)==228640,'Aggregate reconciliation')
    need(sum(failures.values())==228640,'Failure count');out.mkdir();writecsv(out/'job_regime.csv',data);writecsv(out/'job_home_roles.csv',roles);writecsv(out/'static_depot_access.csv',access_rows);writecsv(out/'failure_reasons.csv',[dict(scenario=s,cell=c,algorithm=a,failure_reason=f,count=n) for (s,c,a,f),n in sorted(failures.items())])
    def summary(x):
        keys=['duration_s','completed','unserved','completed_per_vehicle','completed_per_fleet_hour','completed_per_vehicle_hour','zero_service_vehicles','shutdown_vehicle_s','shutdown_share_vehicle_time','driving_vehicle_s','charging_vehicle_s'];return {'jobs':len(x),'means':{k:statistics.mean(r[k] for r in x) for k in keys},'ranges':{k:[min(r[k] for r in x),max(r[k] for r in x)] for k in keys},'duration_median_s':statistics.median(r['duration_s'] for r in x),'duration_p05_p95_s':[statistics.quantiles([r['duration_s'] for r in x],n=100,method='inclusive')[i] for i in (4,94)] if len(x)>1 else None,'sum_counts':{k:sum(r[k] for r in x) for k in ('completed','unserved','expired_while_waiting','expired_after_assignment','other_uncompleted','direct_feasible','direct_infeasible','direct_feasible_unserved','direct_infeasible_unserved')+tuple(f'arrival_{i*10}_{(i+1)*10}min_{k}' for i in range(3) for k in ('requests','unserved'))}}
    strata={};
    for field in ('scenario','cell','algorithm'):
        strata[field]={v:summary([x for x in data if x[field]==v]) for v in sorted({x[field] for x in data})}
    # Descriptive matched-seed shutdown differences; no new hypothesis tests.
    per=defaultdict(list)
    for x in data:per[int(x['seed_index']),x['cell']].append(x['shutdown_vehicle_s'])
    need(len(per)==512 and all(len(v)==6 for v in per.values()),'Seed cells')
    bal={k:statistics.mean(statistics.mean(per[i,b])-statistics.mean(per[i,a]) for i in range(128)) for k,a,b in [('equal','A','A_balanced'),('unequal','A_proportional','A_balanced_unequal_fleet')]}
    report={'status':'R22_UM_REGIME_AUDIT_PASS','scope':'exploratory descriptive, existing confirmatory archives only','new_simulations':0,'pilot_included':False,'receipt_hashes_verified':len(data),'raw_payload_hashes_verified':hash_count,'static_pickup_pairs':len(access_rows),'static_deadline_summary_reconciled_jobs':len(data),'static_reference_only':True,'overall':summary(data),'strata':strata,'shutdown_balancing_vehicle_s_per_run':bal,'failure_reasons':dict(Counter({k:sum(v for (*_,f),v in failures.items() if f==k) for k in {k[-1] for k in failures}})),'output_hashes':{p.name:sha(p) for p in out.glob('*.csv')}}
    with (out/'regime_report.json').open('x') as f:json.dump(report,f,indent=2,sort_keys=True,allow_nan=False);f.write('\n')
    print(json.dumps({k:report[k] for k in ('status','new_simulations','receipt_hashes_verified','raw_payload_hashes_verified','overall','shutdown_balancing_vehicle_s_per_run','failure_reasons')},indent=2),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,required=True);p.add_argument('--source-root',type=Path,required=True);p.add_argument('--original-app',type=Path,required=True);p.add_argument('--output',type=Path,required=True);x=p.parse_args();run(x.workspace.resolve(strict=True),x.source_root.resolve(strict=True),x.original_app.resolve(strict=True),x.output.resolve())
