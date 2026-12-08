"""Read-only prospective depot scoring; never starts simulator."""
import argparse,csv,itertools,json,math,sys
from pathlib import Path
from collections import defaultdict
import networkx as nx
from directed_adapter import (read_sources,verify,sha,BASELINE_HASH,SCENARIOS,POLICY,load_graph,depots,parse_hotspots,require)
LIMIT=22/3.6*(480-10)

def marginals(w):
    w=dict(sorted(w.items())); require(len(w)>=2 and all(math.isfinite(x) and x>0 for x in w.values()),'Invalid positive weights')
    total=math.fsum(w.values()); p={n:x/total for n,x in w.items()}
    other={n:math.fsum(x for j,x in w.items() if j!=n) for n in w}
    q={j:math.fsum(p[i]*w[j]/other[i] for i in w if i!=j) for j in w}
    return p,q,other

def evaluate(g,sites,weights):
    require(g.is_directed(),'Directed graph required'); ids=sorted(sites); require(len(ids)>=3,'At least three sites required')
    require(set(weights)==set(SCENARIOS),'All three scenarios required')
    allnodes=set().union(*(set(w) for w in weights.values())); require(allnodes|set(sites.values()) <= set(g),'Unknown node')
    dist={d:nx.single_source_dijkstra_path_length(g,sites[d],weight='length') for d in ids}
    back={d:nx.single_source_dijkstra_path_length(g.reverse(copy=False),sites[d],weight='length') for d in ids}
    reach={n:nx.descendants(g,n)|{n} for n in allnodes}
    def available(n,ds): return [d for d in ds if n in dist[d] and n in back[d]]
    global_checks={}; probs={}
    for s in SCENARIOS:
        w=weights[s]; p,q,other=marginals(w); probs[s]=(p,q)
        missing=[(i,j) for i in w for j in w if i!=j and j not in reach[i]]
        blocked=sorted(n for n in w if not available(n,ids))
        global_checks[s]={'positive_nodes':len(w),'blocked_nodes':blocked,'blocked_pickup_mass':math.fsum(p[n] for n in blocked),'missing_ordered_od_pairs':len(missing),'ordered_od_pairs':len(w)*(len(w)-1),'missing_pre_duplicate_od_mass':math.fsum(p[i]*w[j]/other[i] for i,j in missing)}
    global_pass=all(not x['blocked_nodes'] and not x['missing_ordered_od_pairs'] for x in global_checks.values())
    diagnostics=[]; valid=[]; metrics={}
    for ds in itertools.combinations(ids,3):
        missing_inter=sum(sites[b] not in dist[a] for a,b in itertools.permutations(ds,2))
        row={'depots':';'.join(ds),'missing_inter_depot_legs':missing_inter}; detail={}; pass_layout=not missing_inter
        for s in SCENARIOS:
            p,q=probs[s]; blocked=[n for n in p if not available(n,ds)]
            row[s+'_covered_nodes']=len(p)-len(blocked); row[s+'_total_nodes']=len(p); row[s+'_blocked_nodes']=';'.join(sorted(blocked)); row[s+'_covered_pickup_mass']=math.fsum(p[n] for n in p if n not in blocked)
            pass_layout=pass_layout and not blocked
        row['selected_layout_gate_pass']=bool(pass_layout); row['global_gate_pass']=global_pass
        row['rank']=None; row['worst_optimistic_coverage']=None; row['mean_deadhead_m']=None
        if global_pass and pass_layout:
            for s in SCENARIOS:
                p,q=probs[s]; a={n:min(dist[d][n] for d in available(n,ds)) for n in p}; b={n:min(back[d][n] for d in available(n,ds)) for n in p}
                catch=defaultdict(list)
                for n in p:
                    d=min(available(n,ds),key=lambda d:(round(dist[d][n],6),d)); catch[d].append(p[n])
                detail[s]={'optimistic_coverage':math.fsum(p[n] for n in p if a[n]<=LIMIT),'pickup_m':math.fsum(p[n]*a[n] for n in p),'return_m':math.fsum(q[n]*b[n] for n in p),'pickup_catchments':{d:math.fsum(catch[d]) for d in ds}}
            c=min(x['optimistic_coverage'] for x in detail.values()); z=math.fsum(x['pickup_m']+x['return_m'] for x in detail.values())/3
            row.update(worst_optimistic_coverage=c,mean_deadhead_m=z); valid.append(((-round(c,12),round(z,6),ds),row)); metrics[ds]=detail
        diagnostics.append(row)
    mapping=None
    if valid:
        valid.sort(key=lambda x:x[0]);
        for i,(_,row) in enumerate(valid,1): row['rank']=i
        ds=valid[0][0][2]; detail=metrics[ds]; shares={d:math.fsum(x['pickup_catchments'][d] for x in detail.values())/3 for d in ds}; roles=sorted(ds,key=lambda d:(round(shares[d],12),d))
        mapping={'proposed_roles':dict(zip(('low','middle','high'),roles)),'mean_reference_pickup_shares':shares,'zero_share_review':any(x==0 for x in shares.values()),'scenario_metrics':detail,'approved':False}
    return {'status':'PROPOSED_MAPPING_REVIEW_ONLY' if mapping else 'BLOCKED','coverage_policy':POLICY,'global_checks':global_checks,'global_gate_pass':global_pass,'candidate_count':len(diagnostics),'selected_layout_gate_pass_count':sum(r['selected_layout_gate_pass'] for r in diagnostics),'ranked_count':len(valid),'mapping':mapping,'simulation_authorised':False,'simulations_executed':0,'optimistic_distance_limit_m':LIMIT},diagnostics

def main():
    p=argparse.ArgumentParser(); p.add_argument('--network-zip',type=Path,required=True);p.add_argument('--review-zip',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    before={str(x):sha(x.read_bytes()) for x in (a.network_zip,a.review_zip)}
    try:
        base=json.loads(verify(Path(__file__).with_name('SOURCE_BASELINE.json').read_bytes(),BASELINE_HASH,'contract baseline')); require(base['coverage_policy']==POLICY,'Policy mismatch')
        data,verified=read_sources(a.network_zip,a.review_zip,base); g=load_graph(data['UM_road_graph.graphml']); require((len(g),g.number_of_edges(),nx.number_strongly_connected_components(g))==(331,717,4),'Graph structure mismatch')
        registry=depots(data['UM_depot_registry.json'],g,base); sites={r['network_depot_id']:r['node'] for r in registry if r['eligible']}; weights={}
        for s in SCENARIOS:
            rows,positive=parse_hotspots(data[s+'_hotspot_locations.csv'],g);require((len(rows),sum(r['positive'] for r in rows),len(positive))==(244,244,180),'Source coverage mismatch'); weights[s]={n:math.fsum(float(r['demand_weight']) for r in rs) for n,rs in positive.items()}
        result,rows=evaluate(g,sites,weights); require(before=={str(x):sha(x.read_bytes()) for x in (a.network_zip,a.review_zip)},'Input archive changed'); result.update(source_fingerprints=verified,source_archives_sha256=before,source_archives_unchanged=True,methodology_sha256=sha(Path(__file__).with_name('METHODOLOGY.md').read_bytes()),networkx_version=nx.__version__)
        with (a.output/'candidate_diagnostics.csv').open('x',newline='') as f:
            wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
    except Exception as e:
        result={'status':'BLOCKED','error':f'{type(e).__name__}: {e}','mapping':None,'simulation_authorised':False}
    (a.output/'selection_report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n'); print(json.dumps(result,indent=2)); return 2 if result['status']=='BLOCKED' else 0
if __name__=='__main__':sys.exit(main())
