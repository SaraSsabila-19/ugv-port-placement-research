"""Static R18.8 input-boundary verifier. No application import or simulation."""
import argparse,csv,io,json,math,shutil,sys
from pathlib import Path
from decimal import Decimal,localcontext
from collections import Counter
import networkx as nx
import shapely
from pyproj import Geod
from directed_adapter import require,sha,load_graph,depots,parse_hotspots,route
from network_config import verified_bytes,runtime_graph,strict_json
from remap_review import remap,rows
from select_depots import evaluate
HERE=Path(__file__).resolve().parent
SCENARIOS=('nominal','academic','hostel')

def manifest_check():
    for ln in (HERE/'SHA256SUMS.txt').read_text().splitlines():
        h,n=ln.split(maxsplit=1); verified_bytes(HERE,{'path':n,'sha256':h})

def check_profile(profile,b,s,c):
    expected={'schema_version':1,'baseline_id':b['baseline_id'],'network_id':'UM','scenario':s,'cell':c,'routing_mode':'directed_review','coverage_policy':b['coverage_policy'],'graph':b['original_source']['graph'],'registry':b['original_source']['registry'],'hotspots':b['candidate_inputs'][s],**b['cells'][c],'operating_point':b['operating_point'],'runtime_enabled':False,'simulation_authorised':False,'remapping_approved':False}
    require(profile==expected,'Profile mismatch: '+s+'/'+c)
    require(sum(profile['fleet'])==12 and sum(profile['ports'])==6,'Incorrect totals')
    require(Counter(profile['initial_vehicle_home_ids'])==dict(zip(profile['role_ids'],profile['fleet'])),'Home identity mismatch')
    require(profile['charging_ports_by_station']==dict(zip(profile['role_ids'],profile['ports'])),'Port identity mismatch')
    return {'scenario':s,'cell':c,'profile_sha256':sha(json.dumps(profile,sort_keys=True,separators=(',',':')).encode()),'activation':'BLOCKED_REVIEW_ONLY'}

def verify(source_root,w2_root,w2_layout="archive"):
    b=strict_json((HERE/'BASELINE.json').read_bytes()); base=strict_json((HERE/'SOURCE_BASELINE.json').read_bytes())
    require(b['status']=='REVIEW_ONLY_NOT_APPROVED' and not any(b[k] for k in ('remapping_approved','runtime_enabled','simulation_authorised','pilot_approved')),'Review-only guard failed')
    original={k:verified_bytes(source_root,spec) for k,spec in b['original_source'].items()}
    w2_paths={k:k if w2_layout=='archive' else k.replace('runtime_source/','nominal/') for k in b['w2_source']}
    w2={k:verified_bytes(w2_root,{'path':w2_paths[k],'sha256':h}) for k,h in b['w2_source'].items()}
    if w2_layout=='campaign':
        # Validate every scenario copy and archived source against the frozen protocol.
        for s in SCENARIOS:
            for name in ('app.py','charging_port_allocator.py'):
                verified_bytes(w2_root,{'path':f'{s}/{name}','sha256':b['w2_source'][f'runtime_source/{name}']})
        verified_bytes(w2_root,{'path':'archived_app.py','sha256':b['w2_source']['runtime_source/app.py']})
    w2p=strict_json(w2['protocol.json']); g=load_graph(original['graph']); gi,ids=runtime_graph(g)
    require((len(g),g.number_of_edges())==(331,717),'Graph identity count mismatch')
    require((len(gi),gi.number_of_edges())==(331,717) and gi.is_directed(),'Converted graph mismatch')
    reg=depots(original['registry'],g,base); eligible={r['network_depot_id']:r['node'] for r in reg if r['eligible']}
    roles=b['proposed_roles']; require(len(set(roles))==3 and all(x in eligible for x in roles),'Invalid selected roles')
    for c,v in b['cells'].items():
        require(v['fleet']==w2p['cells'][c]['fleet'] and v['ports']==w2p['cells'][c]['counts'] and v['role_ids']==roles,'W2 factorial mismatch')
    require(set(b['cells'])==set(w2p['cells']),'Missing factorial cell')
    op=b['operating_point'];require(op['energy_model']==w2p['models']['E0'] and op['condition']==w2p['conditions']['soc25_n150'] and op['arrival_window_s']==w2p['arrival_window_s'] and op['max_sim_s']==w2p['max_sim_s'],'Operating point mismatch')
    # Validate line geometry orientation and endpoints; audit, not physical calibration.
    geod=Geod(ellps='WGS84'); max_endpoint=0.; reverse_count=0; geom_count=0; loops=0; max_relative=0.
    dist=lambda a,b:abs(geod.inv(a[0],a[1],b[0],b[1])[2]); point=lambda n:(gi.nodes[n]['x'],gi.nodes[n]['y'])
    for u,v,k,d in gi.edges(keys=True,data=True):
        require(d['length']==g[str(u)][str(v)][k]['length'],'Edge length changed')
        if u==v:loops+=1
        if 'geometry' not in d: continue
        geom_count+=1; pts=list(d['geometry'].coords); a,z=point(u),point(v)
        f=dist(a,pts[0])+dist(z,pts[-1]); r=dist(a,pts[-1])+dist(z,pts[0]);
        if r<f: reverse_count+=1;pts.reverse()
        max_endpoint=max(max_endpoint,dist(a,pts[0]),dist(z,pts[-1])); geom_length=sum(dist(x,y) for x,y in zip(pts,pts[1:]));max_relative=max(max_relative,abs(geom_length-d['length'])/d['length'])
    # Independently rebuild the exact candidate transformation and lineage, with Decimal precision.
    profiles=[]; summaries=[]; weights={}; all_trace=[]; support=None
    with localcontext() as ctx:
        ctx.prec=100
        for s in SCENARIOS:
            source_rows=rows(original[s]); candidate=verified_bytes(HERE,b['candidate_inputs'][s]); cr,pos=parse_hotspots(candidate,g)
            expected,trace,moved=remap(source_rows,s,g); require(rows(candidate)==expected,'Candidate differs from exact source transform');all_trace+=trace
            require(len(cr)==243 and len(pos)==179,'Unexpected candidate dimensions');
            weights[s]={n:float(sum(Decimal(r['demand_weight']) for r in rs)) for n,rs in pos.items()}
            if support is None:support=set(pos)
            require(set(pos)==support,'Scenario support mismatch')
            for c in b['cells']:
                cfg=strict_json((HERE/'profiles'/f'{s}__{c}.json').read_bytes()); profiles.append(check_profile(cfg,b,s,c))
            summaries.append({'scenario':s,'source_rows':len(source_rows),'candidate_rows':len(cr),'unique_positive_nodes':len(pos),'source_weight':str(sum(Decimal(r['demand_weight']) for r in source_rows)),'candidate_weight':str(sum(Decimal(r['demand_weight']) for r in rows(candidate))),'moved_weight':str(moved)})
    archived_trace=rows((HERE/'evidence/R18_7_source_row_lineage.csv').read_bytes());require([{k:str(v) for k,v in x.items()} for x in all_trace]==archived_trace,'Lineage differs')
    # Unique paths across shared support: compare distances under both node representations.
    sources=support|set(eligible.values()); nchecks=0; max_diff=0.; all_dist={}; integer_dist={}
    for u in sorted(sources):
        a=nx.single_source_dijkstra_path_length(g,u,weight='length'); q=nx.single_source_dijkstra_path_length(gi,ids[u],weight='length');all_dist[u]=a;integer_dist[u]=q
        require({ids[x] for x in a}==set(q),'Reachability changed after node conversion')
        for v in sorted(sources):
            if v not in a:continue
            e=abs(a[v]-q[ids[v]]);require(math.isclose(a[v],q[ids[v]],rel_tol=1e-12,abs_tol=1e-8),'Distance changed after node conversion');nchecks+=1;max_diff=max(max_diff,e)
    od=sum(v in all_dist[u] for u in support for v in support if u!=v);require(od==31862,'Ordered OD support failed')
    grants=0; selected=0; pathchecks=0; different_paths=0
    for d,u in eligible.items():
        for v in sorted(support):
            require(v in all_dist[u] and u in all_dist[v],'Depot round trip missing');grants+=1;selected+=int(d in roles)
            if d not in roles:continue
            for x,y in [(u,v),(v,u)]:
                a=route(g,x,y); q=route(gi,ids[x],ids[y]);require(a is not None and q is not None,'Selected route unavailable');require(math.isclose(a['distance_m'],q['distance_m'],rel_tol=1e-12,abs_tol=1e-8),'Selected edge-route length mismatch');require(math.isclose(q['distance_m'],integer_dist[x][ids[y]],rel_tol=1e-12,abs_tol=1e-8),'Edge-key route disagrees with shortest path length');pathchecks+=1
                different_paths+=int(a['nodes']!=list(map(str,q['nodes'])) or [(str(u),str(v),k) for u,v,k,l in a['edges']]!=[(str(u),str(v),k) for u,v,k,l in q['edges']])
    sel,_=evaluate(g,eligible,weights);require(sel['ranked_count']==20 and list(sel['mapping']['proposed_roles'].values())==roles,'Depot ranking changed')
    for item in summaries:item.update(eligible_round_trips=grants,selected_round_trips=selected,reachable_ordered_OD_pairs=od)
    # Re-hash original and candidate inputs after verification.
    for k,spec in b['original_source'].items():require(verified_bytes(source_root,spec)==original[k],'Source changed during checks')
    for k,h in b['w2_source'].items():require(verified_bytes(w2_root,{'path':w2_paths[k],'sha256':h})==w2[k],'W2 source changed')
    return {'status':'STATIC_CHECKS_PASS_REVIEW_ONLY','baseline_id':b['baseline_id'],'environment':{'python':sys.version.split()[0],'networkx':nx.__version__,'shapely':shapely.__version__},'original_fingerprints_verified':len(original),'w2_fingerprints_verified':len(w2),'w2_layout':w2_layout,'w2_campaign_source_copies_checked':7 if w2_layout=='campaign' else 0,'source_unchanged':True,'profiles_verified':profiles,'scenarios':summaries,'lineage_rows_verified':len(all_trace),'graph':{'nodes':len(gi),'directed_edges':gi.number_of_edges(),'geometry_edges':geom_count,'self_loops':loops,'geometry_reversals_needed':reverse_count,'maximum_endpoint_error_m':max_endpoint,'max_relative_geometry_vs_stored_edge_length_difference':max_relative,'distance_comparisons':nchecks,'max_distance_difference_m':max_diff,'selected_directional_edge_route_checks':pathchecks,'selected_path_representation_differences':different_paths},'eligible_depot_ids':sorted(eligible),'selected_roles':roles,'ranked_triples':sel['ranked_count'],'selected_layout_metrics':sel['mapping']['scenario_metrics'],'remapping_approved':False,'runtime_enabled':False,'simulation_authorised':False,'simulations_executed':0,'remaining_gates':['EXPLICIT_REMAP_AND_ROLE_APPROVAL','LIVE_PINNED_ENVIRONMENT_AND_INPUT_CHECK','RUNTIME_WIRING_AND_DYNAMIC_TESTS','LEGACY_REPLAY_PARITY','STORAGE_GATE','PROTOCOL_FREEZE_AND_SIMULATION_APPROVAL']}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source-root',type=Path,required=True);p.add_argument('--w2-root',type=Path,required=True);p.add_argument('--w2-layout',choices=['archive','campaign'],default='archive');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    require(not a.output.exists(),'Output already exists'); out=a.output.resolve();require(not any(out.is_relative_to(x.resolve()) for x in (a.source_root,a.w2_root,HERE)),'Output must be outside source and package directories');manifest_check()
    report=verify(a.source_root,a.w2_root,a.w2_layout)
    with a.output.open('x') as f:json.dump(report,f,indent=2,allow_nan=False);f.write('\n')
    print(report['status']);print('Profiles:',len(report['profiles_verified']),'| Lineage:',report['lineage_rows_verified'],'| Selected roles:',report['selected_roles']);print('Output:',a.output)
