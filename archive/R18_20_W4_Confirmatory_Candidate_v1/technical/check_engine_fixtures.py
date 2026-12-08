"""Guarded full-app startup candidate. No server, reset, replay or experiment."""
import argparse, ast, hashlib, importlib.util, json, math, os, sys, tempfile
from collections import OrderedDict, Counter
from pathlib import Path
from types import SimpleNamespace
from vehicle_fixtures import run_fixture
from engine_fixtures import run_engine_fixture, extract_methods
HERE=Path(__file__).resolve().parent
R=HERE/'R18_9_isolated_integration_v1'
sys.path.insert(0,str(R))
import check_integration as boundary
from network_config import verified_bytes, runtime_graph, strict_json
from directed_adapter import require, sha, load_graph, depots, route
import networkx as nx

TOP_GUARDS={'run_headless','headless_main','on_start','reset_to_trial','reset_run_state','prepare_run_output_files','run_experiment_batch','scheduler_loop','_v2_scheduler_step_atomic','ensure_scheduler_running','start_experiment_batch'}
ENGINE_GUARDS={'step','advance','dispatch'}

def guarded_source(raw):
    tree=ast.parse(raw); edits=[]; found=set()
    for n in tree.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in TOP_GUARDS:
            found.add(n.name); edits.append(n)
        if isinstance(n,ast.ClassDef) and n.name=='SharedRideEngine':
            for m in n.body:
                if isinstance(m,ast.FunctionDef) and m.name in ENGINE_GUARDS:
                    found.add('SharedRideEngine.'+m.name); edits.append(m)
    require(found==TOP_GUARDS|{'SharedRideEngine.'+x for x in ENGINE_GUARDS},'Guard target mismatch')
    # Preserve all original text except an unconditional exception before each guarded body.
    lines=raw.decode('utf-8').splitlines(keepends=True)
    for n in sorted(edits,key=lambda n:n.body[0].lineno,reverse=True):
        first=n.body[0]; i=first.lineno-1; indent=' '*first.col_offset
        lines.insert(i,indent+'raise RuntimeError("R18.10 validation only: execution blocked")\n')
    out=''.join(lines).encode('utf-8'); compile(out,'<guarded app>','exec')
    checked=ast.parse(out); verified=set()
    for n in checked.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in TOP_GUARDS:
            require(isinstance(n.body[0],ast.Raise),'Missing startup guard');verified.add(n.name)
        if isinstance(n,ast.ClassDef) and n.name=='SharedRideEngine':
            for m in n.body:
                if isinstance(m,ast.FunctionDef) and m.name in ENGINE_GUARDS:
                    require(isinstance(m.body[0],ast.Raise),'Missing engine guard');verified.add('SharedRideEngine.'+m.name)
    require(verified==found,'Guard verification mismatch');return out,sorted(found)

def directional_catalog(g, catalog, weights, marginals, pickup_time, deadline):
    pickup,dropoff=marginals(weights); rows=[]; rev=g.reverse(copy=False)
    for r in catalog:
        n=r['node']; dist,paths=nx.single_source_dijkstra(g,n,weight='length'); ret=nx.single_source_dijkstra_path_length(rev,n,weight='length')
        require(set(weights)<=dist.keys() and set(weights)<=ret.keys(),'Depot round trip missing')
        times={v:pickup_time(paths[v]) for v in weights}
        require(all(math.isfinite(t) and t>=0 for t in times.values()),'Invalid pickup time')
        pick=math.fsum(pickup[v]*dist[v] for v in weights); back=math.fsum(dropoff[v]*ret[v] for v in weights)
        rows.append(dict(r,candidate_id=r['parking_id'],expected_pickup_leg_m=pick,expected_return_leg_m=back,expected_deadhead_m=pick+back,worst_pickup_distance_m=max(dist[v] for v in weights),worst_pickup_time_s=max(times.values()),covered_demand_fraction=math.fsum(pickup[v] for v in weights if times[v]<=deadline),half_deadline_coverage_fraction=math.fsum(pickup[v] for v in weights if times[v]<=deadline/2)))
    rows.sort(key=lambda r:(-r['covered_demand_fraction'],r['expected_deadhead_m'],r['worst_pickup_time_s'],r['candidate_id'],tuple(r['parking'])))
    best=rows[0]
    # Directional distance-only lower bound over nodes with complete two-way support.
    score={v:0. for v in g}
    for n in weights:
        out=nx.single_source_dijkstra_path_length(rev,n,weight='length') # v -> n
        back=nx.single_source_dijkstra_path_length(g,n,weight='length') # n -> v
        score={v:val+pickup[n]*out[v]+dropoff[n]*back[v] for v,val in score.items() if v in out and v in back}
    require(bool(score),'No complete round-trip reference node'); ideal=min(score,key=lambda v:(score[v],int(v))); bound=score[ideal]
    return {'parking':best['parking'],'cost':best['expected_deadhead_m'],'cost_units':'m/reference_request','node':best['node'],'parking_id':best['parking_id'],'method':'directed_stop_aware_pickup_coverage_then_reference_deadhead','demand_model':'weighted_OD_before_duplicate_pair_rejection','max_pickup_time_s':deadline,'covered_demand_fraction':best['covered_demand_fraction'],'unconstrained_lower_bound_m':bound,'unconstrained_best_node':int(ideal),'deadhead_gap_to_unconstrained_bound_percent':100*(best['expected_deadhead_m']-bound)/bound if bound>0 else None,'candidates':rows}

def check_hashes(w2):
    p=strict_json((w2/'protocol.json').read_bytes());require(sha((w2/'protocol.json').read_bytes())=='df591ebef07718f3b28ebe98dbea5b08d8dc6fd225dea18ca7e6d1582c8eb507','Protocol mismatch')
    for n,h in p['fingerprints'].items():verified_bytes(w2,{'path':n,'sha256':h})
    return p

def static(source,w2):
    p=check_hashes(w2); b=strict_json((R/'baseline/BASELINE.json').read_bytes()); live=strict_json((HERE/'evidence/live_R18_9.json').read_bytes())
    fresh=boundary.run(source,w2,'campaign')
    require({k:v for k,v in fresh.items() if k!='environment'}=={k:v for k,v in live.items() if k!='environment'},'R18.9 report mismatch')
    raw=verified_bytes(w2,{'path':'nominal/app.py','sha256':p['fingerprints']['nominal/app.py']}); code,guards=guarded_source(raw)
    # Independent analytical directed-asymmetry fixture, not a simulation.
    g=nx.DiGraph();g.add_weighted_edges_from([(1,2,2),(2,1,7),(2,3,3),(3,2,11)],weight='length')
    cat=[dict(parking_id='TEST',node=1,parking=[0.,0.],snap_distance_m=0.)]
    rr=directional_catalog(g,cat,{2:1,3:1},lambda w:({2:.5,3:.5},{2:.5,3:.5}),lambda path:len(path),10)
    r=rr['candidates'][0];require(r['expected_pickup_leg_m']==3.5 and r['expected_return_leg_m']==12.5,'Directed reference arithmetic failed')
    return p,b,raw,code,guards

def run(source,w2,static_only=False):
    p,b,raw,code,guards=static(source,w2)
    live=strict_json((HERE/'evidence/live_R18_10.json').read_bytes())
    require(live['guarded_app_sha256']==sha(code) and live['wiring_script_sha256']==sha((HERE/'check_directed_startup.py').read_bytes()) and live['status']=='DIRECTED_FULL_APP_STARTUP_PASS_EXPERIMENTS_BLOCKED','R18.10 live fingerprint mismatch')
    report={'status':'STATIC_WIRING_CANDIDATE_PASS_VM_PENDING','source_fingerprints_verified':len(p['fingerprints']),'r18_9_reconciled':True,'guarded_app_sha256':sha(code),'wiring_script_sha256':sha(Path(__file__).read_bytes()),'guarded_entry_points':guards,'directional_arithmetic_fixture':'PASS','full_app_imported':False,'profiles':[],'experimental_simulations_executed':0,'legacy_replays_executed':0,'simulation_authorised':False,'runtime_enabled':False}
    previous=strict_json((HERE/'evidence/live_R18_11.json').read_bytes())
    require(previous['status']=='COMPONENT_FIXTURES_PASS_EXPERIMENTS_BLOCKED' and previous['guarded_app_sha256']==sha(code) and previous['wiring_script_sha256']==sha((HERE/'check_vehicle_fixtures.py').read_bytes()),'R18.11 evidence mismatch')
    require(len(previous['component_fixtures'])==12 and len(previous['profiles'])==12 and not previous['simulation_authorised'] and not previous['runtime_enabled'],'R18.11 scope mismatch')
    extract_methods(raw)
    report['r18_11_evidence_fingerprint']=sha((HERE/'evidence/live_R18_11.json').read_bytes())
    if static_only:return report
    # Require actual recovered protocol environment before import.
    sys.path.insert(0,str(w2)); import runner as runner;import energy_model as em
    runner.checked(full=False)
    req=verified_bytes(w2,{'path':'nominal/results/1795508770863527835/requirements-freeze.txt','sha256':'01c6f428bf006f18b6d2658abb7c4cea94439540423d2360396f1508ac39be4d'})
    import importlib.metadata as md,re
    norm=lambda n:re.sub(r'[-_.]+','-',n).lower()
    expected={norm(n):v for n,v in (x.split('==',1) for x in req.decode().splitlines() if x.strip())};actual={norm(d.metadata['Name']):d.version for d in md.distributions()};require(actual==expected and len(expected)==43,'Full frozen environment mismatch')
    graph_raw=verified_bytes(source,b['original_source']['graph']); reg_raw=verified_bytes(source,b['original_source']['registry']); g0=load_graph(graph_raw)
    registry=depots(reg_raw,g0,strict_json((R/'baseline/SOURCE_BASELINE.json').read_bytes())); catalog=[{'parking_id':r['network_depot_id'],'node':int(r['node']),'parking':[float(r['lat']),float(r['lon'])],'snap_distance_m':float(r['source_snap_distance_m'])} for r in registry if r['eligible']]
    with tempfile.TemporaryDirectory(prefix='R18_10_directed_',dir=HERE.parent) as tmp:
        original_cwd=Path.cwd()
        try:
            for s in ('nominal','academic','hostel'):
                work=Path(tmp)/s; work.mkdir();(work/'app.py').write_bytes(code)
                for n in ('flexible_depot_policy.py','charging_port_allocator.py'):(work/n).write_bytes(verified_bytes(w2,{'path':s+'/'+n,'sha256':p['fingerprints'][s+'/'+n]}))
                hot=verified_bytes(R/'baseline',b['candidate_inputs'][s]);(work/'hotspot_locations.csv').write_bytes(hot);(work/'UM_road_graph.graphml').write_bytes(graph_raw)
                os.chdir(work);sys.path.insert(0,str(work))
                sim=runner.load('r18_10_guarded_'+s,work/'app.py');em.configure_energy(sim,'E0')
                # Bind previously checked route/demand functions to the full application namespace.
                exec(boundary.selected_functions(raw),vars(sim))
                sim.GRAPH_PATH=str(work/'UM_road_graph.graphml')
                sim.PARKING_REGISTRY=[dict(parking_id=r['parking_id'],lat=r['parking'][0],lon=r['parking'][1]) for r in catalog]
                def directed_load():
                    require(sha(Path(sim.GRAPH_PATH).read_bytes())==b['original_source']['graph']['sha256'],'Graph file mismatch')
                    if sim.G is None:
                        sim.G,_=runtime_graph(load_graph(Path(sim.GRAPH_PATH).read_bytes()));sim.clear_path_cache()
                        sim.INPUT_FINGERPRINTS['road_graph']={'filename':'UM_road_graph.graphml','sha256':sha(graph_raw),'size_bytes':len(graph_raw)}
                    require(sim.G.is_directed() and (len(sim.G),sim.G.number_of_edges())==(331,717),'Directed graph mismatch');return sim.G
                def directed_reference(coords):
                    require({tuple(x) for x in coords}=={tuple(r['parking']) for r in catalog},'Parking registry mismatch')
                    return directional_catalog(sim.G,catalog,sim._hotspot_node_weights(),sim._od_marginals,sim.estimate_direct_pickup_completion_s,sim.DEPOT_MAX_PICKUP_TIME_S)
                sim.load_graph=directed_load;sim.find_common_benchmark_depot=directed_reference;sim.initialise_benchmark()
                require(len(sim.HOTSPOT_DATA)==243 and len(sim._hotspot_node_weights())==179,'Demand dimensions mismatch')
                require(sim.INPUT_FINGERPRINTS['hotspots']['sha256']==sha(hot),'Hotspot hash mismatch')
                sim.INPUT_FINGERPRINTS['depot_registry']={'filename':'UM_depot_registry.json','sha256':sha(reg_raw),'size_bytes':len(reg_raw)}
                op=b['operating_point'];sim.EXPERIMENT_CONFIG['S4']={**sim.EXPERIMENT_CONFIG['S4'],'requests':op['condition']['requests'],'initial_soc_range':[op['condition']['soc']]*2};sim.CURRENT_SCENARIO='S4';sim.DEPOT_LAYOUT='three'
                sim.THREE_DEPOT_IDS=tuple(b['proposed_roles']);sim.THREE_DEPOT_PROVENANCE='R18.9 approved fixed UM roles'
                # Test real full-app route prediction without stepping an engine or starting a trial.
                e=object.__new__(sim.SharedRideEngine);e.b=sim;e.leg_cache=OrderedDict();fixture=[]
                u=next(r['node'] for r in catalog if r['parking_id']==b['proposed_roles'][0]);v=next(v for v in sorted(sim._hotspot_node_weights()) if v!=u)
                for a,z in ((u,v),(v,u)):
                    leg=e._leg(a,z,sim.UGV_EMPTY_MASS_KG);ref=route(sim.G,a,z)
                    require(leg is not None and tuple(ref['nodes'])==leg.nodes and math.isclose(leg.distance,ref['distance_m'],abs_tol=1e-8),'Leg route mismatch')
                    require(leg.energy>0 and leg.duration>0 and leg.phases[-1].final_speed==0 and math.isclose(math.fsum(q.distance for q in leg.phases),leg.distance,abs_tol=1e-6),'Leg phase mismatch')
                    en=math.fsum(sim.calculate_driving_energy_Wh(q.force,q.distance,q.duration) for q in leg.phases);require(math.isclose(en,leg.energy,rel_tol=1e-9,abs_tol=1e-6),'Leg energy mismatch')
                    fixture.append({'from':a,'to':z,'distance_m':leg.distance,'duration_s':leg.duration,'predicted_energy_Wh':leg.energy,'phase_energy_Wh':en})
                for c in b['cells']:
                    prof=strict_json((R/'baseline/profiles'/f'{s}__{c}.json').read_bytes());ident=boundary.check_profile(prof,b,s,c)
                    sim.RESEARCH_CHARGER_PORT_COUNTS=prof['charging_ports_by_station'];sim.configure_research_depots(prof['role_ids'],prof['initial_vehicle_home_ids'])
                    meta=sim.build_run_settings('S4','greedy',0,seed=101)
                    require(meta['research_initial_vehicle_depots']==prof['initial_vehicle_home_ids'] and meta['research_configuration']['charging_ports_by_station']==prof['charging_ports_by_station'],'Run settings placement mismatch')
                    require(meta['input_files']['road_graph']['sha256']==sha(graph_raw) and meta['input_files']['hotspots']['sha256']==sha(hot),'Metadata input mismatch')
                    meta['network_validation']={'network_id':'UM','routing_mode':'directed','scenario':s,'cell':c,'profile_sha256':ident['profile_sha256'],'wiring_script_sha256':report['wiring_script_sha256'],'approval_id':'R18.9-APPROVAL-20261204','simulation_authorised':False,'validation_only':True}
                    # No campaign run settings written; record only fixture metadata digest.
                    report['profiles'].append({'scenario':s,'cell':c,'profile_sha256':ident['profile_sha256'],'home_counts':dict(Counter(meta['research_initial_vehicle_depots'])),'ports':meta['research_configuration']['charging_ports_by_station'],'metadata_sha256':sha(json.dumps(meta,sort_keys=True,allow_nan=False).encode()),'network_validation':meta['network_validation']})
                    report.setdefault("component_fixtures",[]).append(run_fixture(sim,prof,s,c))
                    for algo in ('greedy','hungarian'):
                        report.setdefault('bounded_engine_fixtures',[]).append(run_engine_fixture(sim,prof,s,c,algo,raw))
                for fun,args in ((sim.run_headless,('S4','greedy',0)),(sim.reset_to_trial,(0,)),(e.step,())):
                    try:fun(*args)
                    except RuntimeError as ex:require('validation only: execution blocked' in str(ex),'Unexpected guard error')
                    else:raise RuntimeError('Execution guard failed')
                require(not (work/'results').exists(),'Unexpected results directory')
                report.setdefault('scenario_checks',[]).append({'scenario':s,'nodes':len(sim.G),'edges':sim.G.number_of_edges(),'directed':sim.G.is_directed(),'reference_depot':sim.BENCHMARK_DEPOT['parking_id'],'eligible_depots':len(sim.BENCHMARK_DEPOT['candidates']),'leg_prediction_fixtures':fixture,'negative_execution_guards':3})
                sys.path.remove(str(work));os.chdir(original_cwd)
        finally:os.chdir(original_cwd)
    check_hashes(w2)
    for spec in b['original_source'].values():verified_bytes(source,spec)
    require(len(report['profiles'])==12,'Profile count mismatch');report.update(status='DIRECTED_FULL_APP_STARTUP_PASS_EXPERIMENTS_BLOCKED',full_app_imported=True,full_environment_packages_verified=43)
    require(len(report['component_fixtures'])==12,'Component fixture count mismatch')
    require(report['component_fixtures']==previous['component_fixtures'],'R18.11 repeated fixture discrepancy')
    require(len(report['bounded_engine_fixtures'])==24,'Bounded engine fixture count mismatch')
    report['status']='BOUNDED_ENGINE_FIXTURES_PASS_EXPERIMENTS_BLOCKED'
    return report

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--source-root',type=Path,required=True);a.add_argument('--w2-root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);a.add_argument('--static-only',action='store_true');x=a.parse_args();source=x.source_root.resolve();w2=x.w2_root.resolve();out=x.output.resolve();require(not out.exists() and not any(out.is_relative_to(p) for p in (source,w2,HERE)),'Unsafe output path');result=run(source,w2,x.static_only)
    with out.open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    print(result['status']);print('Profiles:',len(result['profiles']),'| Experimental simulations: 0');print('Output:',out)
