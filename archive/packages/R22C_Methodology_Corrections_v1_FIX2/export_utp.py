"""Read-only W2 cohort denominators and static pickup references; no simulator import."""
import argparse,ast,csv,fcntl,functools,hashlib,json,math,statistics
from collections import Counter,defaultdict
from pathlib import Path
PROTOCOL='df591ebef07718f3b28ebe98dbea5b08d8dc6fd225dea18ca7e6d1582c8eb507'
COMPLETION='30d158f719359ca11db29fe03cb9eb378a34928a2c415e5dfab1cb44aea58e73'
APP='2bd9209e6c71249d45aef4984566b5df9c2756ced7882990eb08fbc2a4842705'
# W2 runner passes S4 to run_headless; demand scenarios are separate directory/receipt labels.
RUNTIME_SCENARIO='S4'
ROLES=('P02','P08','P16')
SCENARIOS=('nominal','academic','hostel')
PARAMS='UGV_G UGV_C_RR UGV_RHO UGV_C_D UGV_A UGV_ROTATIONAL_MASS_FACTOR UGV_ACCEL_MAX UGV_V_MAX UGV_T_MOTOR_MAX UGV_GEAR_RATIO UGV_WHEEL_RADIUS UGV_GEAR_EFFICIENCY UGV_ETA UGV_MOTOR_SHAFT_POWER_W UGV_BRAKE_MAX UGV_EMPTY_MASS_KG DT_S BOARDING_DWELL_S'.split()
FUNCS={'_motion_static_data','calculate_motion_step','calculate_stop_motion_step','estimate_direct_pickup_completion_s'}
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def rows(p):
    with p.open(newline='') as f:return list(csv.DictReader(f))
def write(p,r):
    need(r,'empty export')
    with p.open('x',newline='') as f:w=csv.DictWriter(f,fieldnames=list(r[0]));w.writeheader();w.writerows(r)
def hotspot_weights(path, graph):
    """Match frozen load_hotspots/_hotspot_node_weights: blanks inactive."""
    from decimal import Decimal, InvalidOperation
    w=defaultdict(float); active_weights=[]
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.reader(f,strict=True); cols=next(reader,None)
        need(cols,'Empty hotspot CSV'); cols=[x.strip() for x in cols]
        need(all(cols) and len(cols)==len(set(cols)) and {'node','demand_weight'}<=set(cols),'Hotspot columns')
        for values in reader:
            if not values:continue
            need(len(values)==len(cols),'Hotspot row width')
            r=dict(zip(cols,values))
            try:n=Decimal(r['node'].strip())
            except InvalidOperation as e:raise ValueError('Invalid hotspot node') from e
            need(n.is_finite() and n==n.to_integral_value(),'Hotspot integer node')
            n=int(n);need(n in graph,'Hotspot node missing from graph')
            raw=r['demand_weight'].strip()
            if not raw:continue
            x=float(raw);need(math.isfinite(x) and x>=0,'Weight')
            if x>0:w[n]+=x;active_weights.append(x)
    need(len(w)>=2 and math.isfinite(sum(active_weights)),'Hotspot support/total')
    return dict(sorted(w.items()))

def static(root,p):
    import networkx as nx, osmnx as ox
    need(ox.__version__==p['environment']['packages']['osmnx'] and nx.__version__==p['environment']['packages']['networkx'],'Graph library version drift')
    for s in SCENARIOS:
        for name in ('app.py','utp_graph.graphml','hotspot_locations.csv'):
            rel=f'{s}/{name}';need(sha(root/rel)==p['fingerprints'][rel],'Input drift '+rel)
    app=root/'nominal/app.py';need(sha(app)==APP,'App hash')
    tree=ast.parse(app.read_text());ns={'math':math,'lru_cache':functools.lru_cache};names=set(PARAMS)|{'SPEED_KPH','CAMPUS_OPERATING_SPEED_CAP_KPH'};registry=None
    for n in tree.body:
        if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):
            k=n.targets[0].id
            if k=='PARKING_REGISTRY':registry=ast.literal_eval(n.value)
            if k in names:
                need(all(isinstance(x,(ast.Constant,ast.Name,ast.Load,ast.BinOp,ast.Div,ast.UnaryOp,ast.USub)) for x in ast.walk(n.value)),'Unexpected constant expression')
                ns[k]=eval(compile(ast.Expression(n.value),'<frozen constant>','eval'),{'__builtins__':{}},ns)
    need(set(PARAMS)<=ns.keys() and ns['UGV_V_MAX']==22/3.6 and ns['DT_S']==.3 and ns['BOARDING_DWELL_S']==10,'Motion parameters')
    g0=ox.load_graphml(graphml_str=(root/'nominal/utp_graph.graphml').read_text(encoding='utf-8-sig'));need(g0.is_directed() and (len(g0),g0.number_of_edges())==(474,1237),'Archived graph dimensions')
    unpaired=[d for u,v,k,d in g0.edges(keys=True,data=True) if not g0.has_edge(v,u)];length=math.fsum(float(d['length']) for _,_,_,d in g0.edges(keys=True,data=True))
    g=ox.convert.to_undirected(g0);need(not g.is_directed() and nx.is_connected(g),'Runtime graph')
    for _,_,_,d in g.edges(keys=True,data=True):d['length']=float(d['length']);need(math.isfinite(d['length']) and d['length']>0,'Edge length')
    ns['safe_edge_data']=lambda u,v:min(g[u][v].values(),key=lambda d:d['length'])
    fs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in FUNCS];need({n.name for n in fs}==FUNCS,'Pure function set');exec(compile(ast.Module(body=fs,type_ignores=[]),'<frozen motion>','exec'),ns)
    dep={x['parking_id']:int(ox.distance.nearest_nodes(g,x['lon'],x['lat'])) for x in registry if x['parking_id'] in ROLES};need(set(dep)==set(ROLES),'Depot roles')
    weights={};allnodes=set()
    for s in SCENARIOS:
        w=hotspot_weights(root/s/'hotspot_locations.csv',g)
        weights[s]=w;allnodes.update(w)
    table=[];look={}
    for r in ROLES:
        ds,paths=nx.single_source_dijkstra(g,dep[r],weight='length');need(allnodes<=ds.keys(),'Unreachable node')
        for n in sorted(allnodes):
            t=ns['estimate_direct_pickup_completion_s'](paths[n]);need(math.isfinite(t) and t>=10,'Pickup time');look[r,n]=t;table.append(dict(role=r,depot_node=dep[r],pickup_node=n,outbound_m=ds[n],pickup_completion_s=t,within_480s=int(t<=480)))
    coverage=[]
    for s,w in weights.items():
        for r in ROLES:
            covered=[n for n in w if look[r,n]<=480];coverage.append(dict(scenario=s,role=r,positive_nodes=len(w),covered_nodes=len(covered),reference_weight_share=math.fsum(w[n] for n in covered)/math.fsum(w.values()),max_pickup_s=max(look[r,n] for n in w)))
    graph=dict(archived_nodes=len(g0),archived_directed_edges=g0.number_of_edges(),runtime_undirected_edges=g.number_of_edges(),directed_length_m=length,no_reverse_edges=len(unpaired),no_reverse_length_m=math.fsum(float(d['length']) for d in unpaired),depot_nodes=dep,osmnx=ox.__version__,networkx=nx.__version__)
    return look,table,coverage,graph

def runtime_identity(x,rec,context):
    # Never compare raw simulator scenario S4 with the outer demand scenario.
    expected={'run_id':str(rec['run_id']),'trial_seed':str(rec['trial_seed']),
              'trial_index':str(rec['trial_index']),'algorithm':rec['algorithm'],
              'scenario':RUNTIME_SCENARIO}
    for field,value in expected.items():
        need(x.get(field)==value, f"{context}: run {rec['run_id']} identity {field}: expected {value!r}, got {x.get(field)!r}")

def extract(q,w,rec,look):
    a={int(x['request_id']):x for x in q};b={int(x['request_id']):x for x in w};need(len(q)==len(w)==len(a)==len(b)==150 and set(a)==set(b)==set(range(1,151)),'Request identities')
    c=Counter();r=Counter()
    for i,x in a.items():
        z=b[i];t=float(z['arrival_time_s']);need(math.isfinite(t) and 0<=t<=1800 and int(z['max_wait_s'])==480 and abs(t-float(x['created_time_s']))<=1e-5,'Arrival mismatch')
        runtime_identity(x,rec,f'Request {i}')
        need(x['request_completed'] in ('0','1'),'Completion flag');lost=x['request_completed']=='0';k=min(2,int(t//600));c[k,'requests']+=1;c[k,'unserved']+=lost
        if lost:
            need(x['failure_reason'] in ('pickup_deadline_exceeded','pickup_expired') and not x['assigned_time_s'] and not x['pickup_time_s'],'Unexpected W2 failure stage')
        n=int(z['pickup_node']);feas=False
        for role in ROLES:
            yes=look[role,n]<=480;r[role,'covered']+=yes;r[role,'covered_unserved']+=yes and lost;feas|=yes
        c['direct_feasible']+=feas;c['direct_feasible_unserved']+=feas and lost
    need(sum(c[k,'unserved'] for k in range(3))==rec['unserved_requests'] and rec['completed_requests']+rec['unserved_requests']==150,'Receipt endpoint mismatch')
    return c,r

def run(root,out):
    root=root.resolve();out=out.resolve();need(not out.exists() and not out.is_relative_to(root),'Unsafe output directory')
    with (root/'execution.lock').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        need(sha(root/'protocol.json')==PROTOCOL and sha(root/'completion_receipt.json')==COMPLETION,'Frozen protocol/completion drift')
        p=read(root/'protocol.json');comp=read(root/'completion_receipt.json');need(comp['completed_runs']==3084 and comp['protocol_sha256']==PROTOCOL,'Completion identity')
        need(sha(root/'runner.py')==p['fingerprints']['runner.py']=='a03c7cc924108589d0a7754615bfb651d84e6849bf4a8388cfb4020bf3c503d5','Frozen W2 runner drift')
        look,table,coverage,graph=static(root,p);seen=set();jobrows=[];rolerows=[];workloads=defaultdict(set);verified=0
        expected=set(comp['receipt_hashes']);need(expected=={f'{i:04d}.json' for i in range(3084)},'Receipt inventory');need({x.name for x in (root/'receipts').glob('*.json')}==expected,'Live receipt set')
        for i,j in enumerate(p['jobs']):
            name=f'{i:04d}.json';fp=root/'receipts'/name;need(sha(fp)==comp['receipt_hashes'][name],'Receipt hash '+name);rr=read(fp);need(rr['job']==j and rr['job_number']==i and rr['protocol_sha256']==PROTOCOL,'Receipt job identity');verified+=1
            if j['phase']!='extension':continue
            rec=rr['record'];key=(j['index'],j['scenario'],j['cell'],j['algorithm']);need(key not in seen and rec['trial_seed']==p['trial_seeds'][j['index']],'Seed/job identity');seen.add(key)
            need(rec['scenario_id']==j['scenario'] and rec['trial_index']==j['index'] and rec['algorithm']==j['algorithm'],f'Outer demand identity job {i}')
            folder=Path(rec['results_dir']).resolve();need(folder.parent==(root/j['scenario']/'results').resolve() and folder.name==str(rec['run_id']),'Archive location')
            data={}
            for filename in ('request_results.csv','canonical_requests.csv','vehicle_results.csv','run_summary.csv'):
                f=folder/filename;need(sha(f)==rr['archive_checksums'][str(f.resolve())],'Raw hash '+str(f));data[filename]=rows(f)
            need(sha(folder/'canonical_requests.csv')==rec['canonical_sha256'],'Canonical hash');workloads[key[:2]].add(rec['canonical_sha256'])
            v=data['vehicle_results.csv'];need(len(v)==12 and {int(x['vehicle_id']) for x in v}==set(range(1,13)),'Vehicle IDs');need(Counter(x['home_depot_id'] for x in v)==dict(zip(ROLES,p['cells'][j['cell']]['fleet'])),'Home counts');need(all(int(x['home_depot_node'])==graph['depot_nodes'][x['home_depot_id']] for x in v),'Depot mapping mismatch')
            for x in v:runtime_identity(x,rec,f"Vehicle {x['vehicle_id']}")
            c,r=extract(data['request_results.csv'],data['canonical_requests.csv'],rec,look);s=data['run_summary.csv'];need(len(s)==1,'Summary rows');s=s[0]
            runtime_identity(s,rec,'Run summary')
            need(int(s['completed_requests'])==rec['completed_requests'] and int(s['uncompleted_requests'])==rec['unserved_requests'],f'Summary receipt totals job {i}')
            for key0,k in [('direct_depot_feasible_requests','direct_feasible'),('direct_depot_feasible_uncompleted_requests','direct_feasible_unserved')]:need(int(s[key0])==c[k],'Static runtime summary '+key0)
            d=dict(job_number=i,run_id=rec['run_id'],seed_index=j['index'],scenario=j['scenario'],cell=j['cell'],algorithm=j['algorithm'],completed=rec['completed_requests'],unserved=rec['unserved_requests'],duration_s=rec['duration_s'],direct_feasible=c['direct_feasible'],direct_feasible_unserved=c['direct_feasible_unserved'])
            for k in range(3):
                for field in ('requests','unserved'):d[f'arrival_{k*10}_{(k+1)*10}min_{field}']=c[k,field]
            jobrows.append(d)
            for role in ROLES:rolerows.append(dict(job_number=i,scenario=j['scenario'],role=role,pickup_within_480s=r[role,'covered'],unserved_within_480s=r[role,'covered_unserved']))
            if len(jobrows)%256==0:print(f'Verified {len(jobrows)}/3072',flush=True)
        need(len(jobrows)==3072 and len(seen)==3072 and len(workloads)==384 and all(len(x)==1 for x in workloads.values()),'Matched coverage')
        need(sum(x['completed'] for x in jobrows)==381233 and sum(x['unserved'] for x in jobrows)==79567,'Frozen totals');coh=[]
        for k in range(3):
            n=sum(x[f'arrival_{k*10}_{(k+1)*10}min_requests'] for x in jobrows);u=sum(x[f'arrival_{k*10}_{(k+1)*10}min_unserved'] for x in jobrows);coh.append(dict(arrival_cohort=f'{k*10}-{(k+1)*10}min',requests=n,unserved=u,unserved_rate=u/n,unserved_per_run=u/3072))
        need(sum(x['requests'] for x in coh)==460800 and [x['unserved'] for x in coh]==[0,10447,69120],'Archived cohort loss totals')
        for x in coverage:
            a=[r for r in rolerows if r['scenario']==x['scenario'] and r['role']==x['role']];need(len(a)==1024,'Coverage group');x['actual_request_instances']=len(a)*150;x['actual_covered_instances']=sum(r['pickup_within_480s'] for r in a);x['actual_coverage_share']=x['actual_covered_instances']/x['actual_request_instances']
        out.mkdir();write(out/'utp_job_cohorts.csv',jobrows);write(out/'utp_job_depot_access.csv',rolerows);write(out/'utp_static_access.csv',table);write(out/'utp_depot_coverage.csv',coverage);write(out/'utp_arrival_cohorts.csv',coh)
        report=dict(status='R22C_UTP_EXPORT_PASS',new_simulations=0,receipt_hashes_verified=verified,raw_payload_hashes_verified=3072*4,graph=graph,cohorts=coh,coverage=coverage,output_hashes={f.name:sha(f) for f in sorted(out.glob('*.csv'))},scope='exploratory existing W2 archives; four selected raw files per fresh job, not full archive rehash')
        (out/'utp_export_report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);v=a.parse_args();run(v.root,v.output)
