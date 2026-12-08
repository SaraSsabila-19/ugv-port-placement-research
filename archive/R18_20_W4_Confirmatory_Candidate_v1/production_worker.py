"""Production worker candidate: real demand preparation; execution gate remains closed."""
import argparse,os,sys,json,shutil,re,importlib.metadata as md,csv,io,math,hashlib
from pathlib import Path
from collections import Counter
from production_contract import *
sys.path.insert(0,str(HERE/'technical'))
import check_directed_startup as startup
from completed_archive import original_functions
from engine_fixtures import extract_methods

def run_id(j):return 'W4-'+j['phase'].upper()+'-'+j['id']

def prepare(source,w2,case,j):
    check_job(j);need(sys.flags.optimize==0 and sys.dont_write_bytecode,'Use -B without optimisation')
    need(all(not case.is_relative_to(k) for k in (source,w2,HERE)),'Unsafe worker path')
    p,b,raw,code,guards=startup.static(source,w2)
    ident={'job':j,'baseline_id':profile(j)['baseline_id'],'routing_mode':'directed','approval_id':'R18.9-APPROVAL-20261204','guarded_app_sha256':startup.sha(code),'worker_sha256':sha(HERE/'production_worker.py'),'contract_sha256':sha(HERE/'production_contract.py'),'technical_manifest_sha256':sha(HERE/'technical/SHA256SUMS.txt'),'original_app_sha256':startup.sha(raw),'simulation_authorised':False};need(ident['guarded_app_sha256']=='86b01604443978687e8b4f01c4643f8239635cd529b3dd98d0c4ede051711f62','Guarded source mismatch')
    req=startup.verified_bytes(w2,{'path':'nominal/results/1795508770863527835/requirements-freeze.txt','sha256':'01c6f428bf006f18b6d2658abb7c4cea94439540423d2360396f1508ac39be4d'})
    norm=lambda n:re.sub(r'[-_.]+','-',n).lower();expected={norm(n):v for n,v in (line.split('==',1) for line in req.decode().splitlines() if line.strip())};actual={norm(d.metadata['Name']):d.version for d in md.distributions()};need(actual==expected and len(actual)==43,'Frozen environment mismatch')
    sys.path.insert(0,str(w2));import runner,energy_model as em
    need(runner.checked(full=False)==p,'Frozen runner mismatch')
    prof=profile(j);s=j['scenario'];c=j['cell'];startup.boundary.check_profile(prof,b,s,c)
    graph_raw=startup.verified_bytes(source,b['original_source']['graph']);reg_raw=startup.verified_bytes(source,b['original_source']['registry']);hot=startup.verified_bytes(startup.R/'baseline',b['candidate_inputs'][s]);g0=startup.load_graph(graph_raw)
    registry=startup.depots(reg_raw,g0,startup.strict_json((startup.R/'baseline/SOURCE_BASELINE.json').read_bytes()));catalog=[{'parking_id':r['network_depot_id'],'node':int(r['node']),'parking':[float(r['lat']),float(r['lon'])],'snap_distance_m':float(r['source_snap_distance_m'])} for r in registry if r['eligible']]
    work=case/s;work.mkdir();(work/'app.py').write_bytes(code);(work/'hotspot_locations.csv').write_bytes(hot);(work/'UM_road_graph.graphml').write_bytes(graph_raw)
    for n in ('flexible_depot_policy.py','charging_port_allocator.py'):(work/n).write_bytes(startup.verified_bytes(w2,{'path':s+'/'+n,'sha256':p['fingerprints'][s+'/'+n]}))
    os.chdir(work);sys.path.insert(0,str(work));sim=runner.load('r1816_guarded_worker',work/'app.py');em.configure_energy(sim,'E0');exec(startup.boundary.selected_functions(raw),vars(sim));sim.GRAPH_PATH=str(work/'UM_road_graph.graphml');sim.PARKING_REGISTRY=[dict(parking_id=r['parking_id'],lat=r['parking'][0],lon=r['parking'][1]) for r in catalog]
    def directed_load():
        need(sha(Path(sim.GRAPH_PATH))==b['original_source']['graph']['sha256'],'Graph file mismatch')
        if sim.G is None:
            sim.G,_=startup.runtime_graph(startup.load_graph(Path(sim.GRAPH_PATH).read_bytes()));sim.clear_path_cache();sim.INPUT_FINGERPRINTS['road_graph']={'filename':'UM_road_graph.graphml','sha256':startup.sha(graph_raw),'size_bytes':len(graph_raw)}
        need(sim.G.is_directed() and (len(sim.G),sim.G.number_of_edges())==(331,717),'Directed graph mismatch');return sim.G
    def directed_reference(coords):
        need({tuple(x) for x in coords}=={tuple(r['parking']) for r in catalog},'Parking registry mismatch');return startup.directional_catalog(sim.G,catalog,sim._hotspot_node_weights(),sim._od_marginals,sim.estimate_direct_pickup_completion_s,sim.DEPOT_MAX_PICKUP_TIME_S)
    sim.load_graph=directed_load;sim.find_common_benchmark_depot=directed_reference;sim.initialise_benchmark();need(len(sim.HOTSPOT_DATA)==243 and len(sim._hotspot_node_weights())==179,'Hotspot dimensions')
    sim.INPUT_FINGERPRINTS['depot_registry']={'filename':'UM_depot_registry.json','sha256':startup.sha(reg_raw),'size_bytes':len(reg_raw)}
    sim.EXPERIMENT_CONFIG['S4']={**sim.EXPERIMENT_CONFIG['S4'],'requests':150,'initial_soc_range':[.25,.25]};sim.CURRENT_SCENARIO='S4';sim.DEPOT_LAYOUT='three';sim.THREE_DEPOT_IDS=tuple(b['proposed_roles']);sim.THREE_DEPOT_PROVENANCE='R18.9 approved fixed UM roles';sim.RESEARCH_CHARGER_PORT_COUNTS=prof['charging_ports_by_station'];sim.configure_research_depots(prof['role_ids'],prof['initial_vehicle_home_ids']);sim.TRIAL_SEEDS=pool(j['phase']);sim._make_run_id=lambda:run_id(j)
    need(sim.ARRIVAL_WINDOW_S==1800 and sim.MAX_WAIT_S==480 and sim.EXPERIMENT_CONFIG['S4']['vehicles']==12,'Operating point mismatch')
    return sim,prof,raw,ident,p,b

def workload(sim,j):
    check_job(j);demand_seed=sim.derive_trial_seed(j['seed'],'demand');arrival_seed=sim.derive_trial_seed(j['seed'],'arrival')
    od,records=sim.prepare_canonical_trial(150,demand_seed=demand_seed,arrival_seed=arrival_seed)
    need(len(od)==len(records)==150 and len(set(od))==150,'Canonical workload count or duplicate')
    need([r.request_id for r in records]==list(range(1,151)) and all((r.pickup_node,r.dropoff_node)==pair and r.pickup_node!=r.dropoff_node and 0<=r.arrival_time_s<=1800 and r.max_wait_s==480 for r,pair in zip(records,od)),'Canonical rows invalid')
    need(all(x.arrival_time_s<=y.arrival_time_s for x,y in zip(records,records[1:])),'Arrival order')
    buf=io.StringIO(newline='');writer=csv.DictWriter(buf,fieldnames=sim.CanonicalRequest._fields);writer.writeheader();writer.writerows(r._asdict() for r in records)
    raw=buf.getvalue().encode('utf-8')
    return raw,hashlib.sha256(raw).hexdigest()

def verify_guards(sim,raw):
    # Compile the original seven execution definitions but do not bind or call them.
    funcs=original_functions(raw);methods=extract_methods(raw)
    need(len(funcs)==4 and len(methods)==3,'Original execution definitions missing')
    for f,args in ((sim.run_headless,('S4','greedy',0)),(sim.reset_to_trial,(0,))):
        try:f(*args)
        except RuntimeError as e:need('validation only: execution blocked' in str(e),'Wrong guard exception')
        else:raise RuntimeError('Execution guard failed')
    return len(funcs)+len(methods)

def inspect_scenario(source,w2,case,scenario):
    selected=[j for j in jobs('technical') if j['scenario']==scenario];sim,_,raw,ident,p,b=prepare(source,w2,case,selected[0]);compiled=verify_guards(sim,raw);out=[];matched={}
    for j in selected:
        prof=profile(j);sim.RESEARCH_CHARGER_PORT_COUNTS=prof['charging_ports_by_station'];sim.configure_research_depots(prof['role_ids'],prof['initial_vehicle_home_ids']);sim._make_run_id=lambda j=j:run_id(j)
        data,h=workload(sim,j);again,hh=workload(sim,j);need(data==again and h==hh,'Nondeterministic generation');need(matched.setdefault(j['seed_index'],h)==h,'Factorial demand mismatch')
        meta=sim.build_run_settings('S4',j['algorithm'],j['seed_index'],seed=j['seed']);need(meta['research_initial_vehicle_depots']==prof['initial_vehicle_home_ids'] and meta['research_configuration']['charging_ports_by_station']==prof['charging_ports_by_station'],'Placement metadata')
        need(meta['input_files']['road_graph']['sha256']==prof['graph']['sha256'] and meta['input_files']['hotspots']['sha256']==prof['hotspots']['sha256'],'Input metadata')
        out.append({'job':j,'canonical_sha256':h,'requests':150,'repeat_exact':True,'placement_verified':True})
    need(len(set(matched.values()))==2,'Seed workloads identical');need(not (case/scenario/'results').exists(),'Unexpected simulation outputs')
    startup.check_hashes(w2)
    for spec in b['original_source'].values():startup.verified_bytes(source,spec)
    return {'scenario':scenario,'jobs':out,'compiled_execution_definitions':compiled,'simulation_executed':False,'guarded_backend_sha256':ident['guarded_app_sha256']}

def run_production(*args,**kwargs):
    # Explicitly non-runnable until a separate reviewed production release.
    execution_gate()

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--source-root',type=Path,required=True);a.add_argument('--w2-root',type=Path,required=True);a.add_argument('--case',type=Path,required=True);a.add_argument('--scenario',choices=SCENARIOS,required=True);a.add_argument('--output',type=Path,required=True);x=a.parse_args();check_draft();case=x.case.resolve(strict=True);out=x.output.resolve();need(not out.exists() and out.parent==case,'Output must be a fresh file inside the case');r=inspect_scenario(x.source_root.resolve(strict=True),x.w2_root.resolve(strict=True),case,x.scenario);write(out,r)
