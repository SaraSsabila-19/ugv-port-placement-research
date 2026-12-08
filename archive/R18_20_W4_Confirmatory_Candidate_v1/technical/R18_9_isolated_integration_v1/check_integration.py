"""R18.9: isolated W2 function boundary integration. Never imports app or runs a trial."""
import argparse,ast,csv,hashlib,io,json,logging,math,random,sys,types
from pathlib import Path
from collections import Counter
from typing import Tuple
import networkx as nx
import pandas as pd
HERE=Path(__file__).resolve().parent
B=HERE/'baseline';sys.path.insert(0,str(B))
from verify_baseline import verify,manifest_check,check_profile
from network_config import verified_bytes,runtime_graph,strict_json
from directed_adapter import require,sha,load_graph,depots,route

NAMES=('configure_research_depots','get_depot_allocation','_research_charger_port_mapping','clear_path_cache','shortest_path','safe_edge_data','haversine','edge_coords','interpolate_on_edge','generate_trial_demand')

def selected_functions(source):
    tree=ast.parse(source); found={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in NAMES}
    require(set(found)==set(NAMES),'Frozen function set mismatch')
    # Only these functions are compiled; no imports, decorators, app startup or engine.
    for n in found.values():require(not n.decorator_list,'Unexpected decorator')
    safe=found['safe_edge_data']; old=ast.unparse(safe)
    require('min(data_all.values(), key=lambda d: d.get(\'length\', 0.0))' in old,'W2 edge selector changed')
    replacement=ast.parse('''def safe_edge_data(u,v):
    data_all=G.get_edge_data(u,v)
    if data_all is None:
        raise RuntimeError(f"Missing directed edge {u}->{v}")
    return min(data_all.items(),key=lambda item:(item[1]['length'],type(item[0]).__name__,str(item[0])))[1]
''').body[0]
    found['safe_edge_data']=replacement
    demand=found['generate_trial_demand']; changed=0
    for n in ast.walk(demand):
        if isinstance(n,ast.ExceptHandler) and ast.unparse(n.type)=='(nx.NetworkXNoPath, nx.NodeNotFound)':
            require(len(n.body)==1 and isinstance(n.body[0],ast.Continue),'Unexpected OD handler');n.body=ast.parse('raise RuntimeError("Unreachable directed OD; no resampling permitted")').body;changed+=1
    require(changed==1,'OD guard not inserted exactly once')
    return compile(ast.fix_missing_locations(ast.Module(body=list(found.values()),type_ignores=[])),'<isolated W2 functions>','exec')

def run(source_root,w2_root,layout):
    manifest_check(); a=strict_json((HERE/'APPROVAL.json').read_bytes()); b=strict_json((B/'BASELINE.json').read_bytes()); live=strict_json((HERE/'evidence/live_R18_8.json').read_bytes())
    require(a['baseline_sha256']==sha((B/'BASELINE.json').read_bytes()) and a['live_report_sha256']==sha((HERE/'evidence/live_R18_8.json').read_bytes()),'Approval fingerprints differ')
    require(a['approval_text']=='I approve the proposed hotspot remapping, depot role mapping and isolated simulator integration. Proceed with R18.9. Experimental simulations remain unauthorised.' and a['isolated_integration_approved'] is True and a['experimental_simulation_authorised'] is False and a['full_runtime_enabled'] is False and a['legacy_replay_authorised'] is False,'Approval scope invalid')
    require(a['role_ids']==b['proposed_roles']==live['selected_roles'] and a['remapping']=={'from':'5740264791','to':'11413936359','preserve_all_weight':True},'Approval mapping mismatch')
    fresh=verify(source_root,w2_root,layout)
    for k in ('baseline_id','profiles_verified','scenarios','lineage_rows_verified','graph','selected_roles','eligible_depot_ids','ranked_triples'):
        require(fresh[k]==live[k],f'Live report comparison failed: {k}')
    prefix='runtime_source' if layout=='archive' else 'nominal'
    app=verified_bytes(w2_root,{'path':prefix+'/app.py','sha256':b['w2_source']['runtime_source/app.py']})
    allocator=verified_bytes(w2_root,{'path':prefix+'/charging_port_allocator.py','sha256':b['w2_source']['runtime_source/charging_port_allocator.py']})
    code=selected_functions(app); compile(app,'<original W2 app>','exec')
    # Allocator contains only standard imports and class definition; check AST before isolated execution.
    at=ast.parse(allocator);require(all(isinstance(n,(ast.Expr,ast.Import,ast.ImportFrom,ast.ClassDef)) for n in at.body),'Allocator top-level code changed'); al={};exec(compile(at,'<frozen allocator>','exec'),al)
    graph_bytes=verified_bytes(source_root,b['original_source']['graph']); g0=load_graph(graph_bytes);g,ids=runtime_graph(g0)
    raw=verified_bytes(source_root,b['original_source']['registry']);reg=depots(raw,g0,strict_json((B/'SOURCE_BASELINE.json').read_bytes()));catalog=[{'parking_id':r['network_depot_id'],'node':ids[r['node']],'parking':[float(r['lat']),float(r['lon'])],'snap_distance_m':float(r['source_snap_distance_m'])} for r in reg if r['eligible']]
    checks=[]; support=set(); per=[]
    for s in ('nominal','academic','hostel'):
        hot=verified_bytes(B,b['candidate_inputs'][s]); rows=list(csv.DictReader(io.StringIO(hot.decode())));records=[dict(r,node=int(r['node']),demand_weight=float(r['demand_weight'])) for r in rows];support={r['node'] for r in records if r['demand_weight']>0}
        for c in b['cells']:
            profile=strict_json((B/'profiles'/f'{s}__{c}.json').read_bytes());identity=check_profile(profile,b,s,c)
            ns={'G':g,'HOTSPOT_DATA':records,'BENCHMARK_DEPOT':{'candidates':catalog},'_RESEARCH_DEPOT_CONFIGURATION':None,'RESEARCH_CHARGER_PORT_COUNTS':profile['charging_ports_by_station'],'RESEARCH_CHARGE_START_SOC_FRACTION':.8,'RESEARCH_CHARGE_STOP_SOC_FRACTION':.95,'_PATH_CACHE':{},'_PATH_CACHE_GRAPH':None,'_ROUTE_TIME_ENERGY_CACHE':{},'nx':nx,'pd':pd,'math':math,'random':random,'Tuple':Tuple,'logger':logging.getLogger('R18.9')}
            exec(code,ns)
            ns['configure_research_depots'](profile['role_ids'],profile['initial_vehicle_home_ids']); homes=ns['get_depot_allocation'](12);ports=ns['_research_charger_port_mapping']()
            require([r['parking_id'] for r in homes]==profile['initial_vehicle_home_ids'] and ports==profile['charging_ports_by_station'],'W2 allocation mismatch')
            # Synthetic simultaneous requests only: no actual vehicle dynamics or time loop.
            alloc=al['ChargingPortAllocator'](ports); grant=alloc.allocate(0.,.3,{i+1:(r['parking_id'],True) for i,r in enumerate(homes)})
            require(all(len(grant['occupied'][k])==v for k,v in ports.items()) and len(grant['plugged_vehicle_ids'])==6,'Allocator grant mismatch')
            # Exercise W2 OD sampler with a small arbitrary test fixture seed, not campaign seeds.
            od=ns['generate_trial_demand'](8,demand_seed=101);require(len(set(od))==8 and all(u!=v and u in support and v in support and nx.has_path(g,u,v) for u,v in od),'OD unit fixture mismatch')
            if c=='A':
                # Compare actual W2 shortest-path/cache/geometry helpers against adapter on every selected route.
                n=0;maxdiff=0.
                for pid in profile['role_ids']:
                    home=next(r['node'] for r in catalog if r['parking_id']==pid)
                    for v in sorted(support):
                        for u,w in ((home,v),(v,home)):
                            path=ns['shortest_path'](u,w); ref=route(g,u,w);require(path==ref['nodes'],'Path mismatch')
                            dist=sum(ns['safe_edge_data'](x,y)['length'] for x,y in zip(path,path[1:])); maxdiff=max(maxdiff,abs(dist-ref['distance_m']));require(math.isclose(dist,ref['distance_m'],abs_tol=1e-8),'Distance mismatch');n+=1
                require(n==1074,'Route count mismatch'); per.append({'scenario':s,'directional_routes':n,'maximum_distance_difference_m':maxdiff})
                # Verify geometry interpolation on each distinct directed node pair.
                for u,v in set(g.edges()):
                    for f in (0.,.5,1.):
                        point=ns['interpolate_on_edge'](u,v,f);require(all(math.isfinite(q) for q in point),'Nonfinite geometry')
                        if f==0.: require(point==(g.nodes[u]['x'],g.nodes[u]['y']),'Start endpoint mismatch')
                        if f==1.: require(point==(g.nodes[v]['x'],g.nodes[v]['y']),'End endpoint mismatch')
            checks.append({'scenario':s,'cell':c,'profile_sha256':identity['profile_sha256'],'home_counts':dict(Counter(r['parking_id'] for r in homes)),'ports':ports,'fixture_grants':len(grant['plugged_vehicle_ids']),'fixture_od_pairs':len(od),'network_id':'UM','simulation_authorised':False})
    # Last namespace: enforce unreachable OD failure and graph cache invalidation with tiny directed fixture.
    tiny=nx.MultiDiGraph();tiny.add_nodes_from([1,2]);ns['G']=tiny;ns['HOTSPOT_DATA']=[{'node':1,'demand_weight':1.},{'node':2,'demand_weight':1.}]
    require(ns['shortest_path'](1,2)==[] and ns['_PATH_CACHE_GRAPH'] is tiny,'Cache replacement guard failed')
    try:ns['generate_trial_demand'](1,demand_seed=101)
    except RuntimeError as e:require('no resampling' in str(e),'Wrong failure')
    else:raise RuntimeError('Unreachable OD not rejected')
    tiny.add_edge(1,2,key=2,length=1.);tiny.add_edge(1,2,key=1,length=1.);ns['clear_path_cache']();require(ns['shortest_path'](1,2)==[1,2] and ns['safe_edge_data'](1,2) is tiny[1][2][1],'Directed parallel tie/cache failure')
    require(ns['shortest_path'](2,1)==[],'Reverse edge fabricated')
    require(verified_bytes(source_root,b['original_source']['graph'])==graph_bytes and verified_bytes(source_root,b['original_source']['registry'])==raw,'Source mutated')
    for k,h in b['w2_source'].items():verified_bytes(w2_root,{'path':k if layout=='archive' else k.replace('runtime_source/','nominal/'),'sha256':h})
    return {'status':'ISOLATED_BOUNDARY_PASS_RUNTIME_BLOCKED','approval_id':a['decision_id'],'baseline_id':b['baseline_id'],'environment':fresh['environment'],'live_report_fields_reconciled':8,'profile_checks':checks,'route_checks':per,'geometry_node_pairs_per_scenario':len(set(g.edges())),'geometry_fractions_per_pair':3,'negative_guards':['unreachable OD fails','one-way reverse fails','parallel edge deterministic','graph replacement invalidates cache'],'historical_source_unchanged':True,'full_app_imported':False,'vehicle_engine_executed':False,'experimental_simulations_executed':0,'runtime_enabled':False,'simulation_authorised':False,'remaining':['Full app wiring and startup guards','Motion/energy/dispatch/station selection tests','Network-scoped run settings and receipts','Legacy replay parity with pinned environment','Storage gate','Protocol freeze and explicit experimental approval']}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source-root',type=Path,required=True);p.add_argument('--w2-root',type=Path,required=True);p.add_argument('--w2-layout',choices=['archive','campaign'],default='campaign');p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();require(not out.exists() and not any(out.is_relative_to(r.resolve()) for r in (HERE,a.source_root,a.w2_root)),'Unsafe output path');report=run(a.source_root,a.w2_root,a.w2_layout)
    with out.open('x') as f:json.dump(report,f,indent=2,allow_nan=False);f.write('\n')
    print(report['status']);print('Profiles:',len(report['profile_checks']),'| Directional routes:',sum(r['directional_routes'] for r in report['route_checks']));print('Output:',out)
