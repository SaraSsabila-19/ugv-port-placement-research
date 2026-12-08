"""R17.8C standalone archive preflight. No simulator entry point or mutation of inputs."""
from __future__ import annotations
import argparse, ast, csv, hashlib, io, json, math, sys, zipfile
from collections import defaultdict
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
import networkx as nx
VERSION='1.2-preflight.1'
POLICY='ANY_ELIGIBLE_DEPOT'
BASELINE_HASH='829dfb1552d18c673852868258f2396b34b5c88d86f2a16dce3cd1826ba7a401'
SCENARIOS=('nominal','academic','hostel')
ALLOWED={'service','tertiary','residential','unclassified','tertiary_link'}
class Blocked(ValueError): pass

def require(ok, message):
    if not ok: raise Blocked(message)

def sha(data): return hashlib.sha256(data).hexdigest()
def verify(data, expected, name):
    require(sha(data)==expected, f'Fingerprint mismatch: {name}')
    return data

def finite_length(value):
    try: v=float(value)
    except (ValueError,TypeError,OverflowError): raise Blocked(f'Invalid edge length: {value!r}')
    require(math.isfinite(v) and v>0, f'Non-positive or nonfinite edge length: {value!r}; zero requires review')
    return v

def normalize(g):
    require(isinstance(g,nx.MultiDiGraph) and g.is_directed(), 'Directed MultiDiGraph required')
    require(all(isinstance(n,str) for n in g), 'String node IDs required')
    copy=g.copy()
    for u,v,k,d in copy.edges(keys=True,data=True):
        h=d.get('highway')
        if isinstance(h,str) and h.startswith('['):
            try: h=ast.literal_eval(h)
            except (ValueError,SyntaxError): raise Blocked('Malformed highway attribute')
        kinds=h if isinstance(h,list) else [h]
        require(bool(kinds) and all(isinstance(x,str) and x in ALLOWED for x in kinds), f'Unsupported vehicle road {u}/{v}/{k}: {h!r}')
        d['length']=finite_length(d.get('length'))
    require(set(g.edges(keys=True))==set(copy.edges(keys=True)), 'Edge identity changed')
    return copy

def load_graph(data):
    g=nx.read_graphml(io.BytesIO(data),node_type=str,force_multigraph=True)
    return normalize(g)

def route(g,src,dst):
    """Deterministic minimum edge key for each selected path leg; None if unreachable.
    Node path ties follow frozen GraphML insertion order and pinned NetworkX version.
    Not yet integrated into vehicle motion or energy prediction.
    """
    try: nodes=nx.shortest_path(g,src,dst,weight='length')
    except nx.NetworkXNoPath: return None
    legs=[]
    for u,v in zip(nodes,nodes[1:]):
        k,d=min(g[u][v].items(),key=lambda item:(item[1]['length'],type(item[0]).__name__,str(item[0])))
        legs.append((u,v,k,d['length']))
    return {'nodes':nodes,'edges':legs,'distance_m':sum(x[3] for x in legs)}

def covered(pairs): return any(a and b for a,b in pairs)

def depots(data,g,baseline):
    rows=json.loads(data); expected={x['id']:(x['distance_m'],status) for status in ('eligible','excluded') for x in baseline['depot_registry'][status]}
    require(len(rows)==len(expected)==12,'Depot count mismatch'); found=set(); out=[]
    for r in rows:
        pid=r['parking_id']; require(pid in expected and pid not in found, f'Unexpected/duplicate depot {pid}'); found.add(pid)
        distance=float(r['source_snap_distance_m']); require(math.isfinite(distance) and distance>=0,'Invalid depot snap distance')
        eligible=distance<=50.0; require((distance,'eligible' if eligible else 'excluded')==expected[pid],f'Depot eligibility differs: {pid}')
        node=str(r['node']); require(node in g,f'Depot node missing: {pid}')
        out.append(dict(r,node=node,network_depot_id='UM:'+pid,eligible=eligible))
    require(len([r for r in out if r['eligible']])==6,'Expected six eligible depots'); return out

def parse_hotspots(data,g):
    reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig'),newline=''))
    require(reader.fieldnames==['name','lat','lon','category','demand_weight','node'],'Unexpected hotspot header')
    rows=[]; positive=defaultdict(list)
    for r in reader:
        require(None not in r and all(x is not None for x in r.values()),'Malformed hotspot row')
        try: w=Decimal(r['demand_weight'])
        except InvalidOperation: raise Blocked('Invalid hotspot weight')
        require(w.is_finite() and w>=0,'Invalid hotspot weight'); node=r['node']; require(bool(node),'Empty node ID')
        require(w==0 or node in g,f'Positive hotspot absent from graph: {node}')
        row=dict(r,source_csv_line=reader.line_num,positive=w>0,node_present=node in g); rows.append(row)
        if w>0: positive[node].append(row)
    return rows,positive

def matrix(g,eligible,positive):
    result=[]; reverse=g.reverse(copy=False)
    for d in eligible:
        src=d['node']; outbound=nx.single_source_dijkstra_path_length(g,src,weight='length'); inbound=nx.single_source_dijkstra_path_length(reverse,src,weight='length')
        for node,rows in sorted(positive.items()):
            a,b=node in outbound,node in inbound
            with localcontext() as ctx:
                ctx.prec=100
                weight=str(sum(Decimal(r['demand_weight']) for r in rows))
            result.append(dict(depot_id=d['parking_id'],network_depot_id=d['network_depot_id'],depot_node=src,depot_source_snap_distance_m=d['source_snap_distance_m'],hotspot_node=node,source_csv_line_numbers=';'.join(str(r['source_csv_line']) for r in rows),source_names=json.dumps([r['name'] for r in rows]),source_weights=json.dumps([r['demand_weight'] for r in rows]),aggregated_weight=weight,outbound_reachable=a,outbound_distance_m=outbound.get(node),return_reachable=b,return_distance_m=inbound.get(node),same_depot_round_trip=a and b,unreachable_reason=';'.join(x for x,ok in [('no_outbound',a),('no_return',b)] if not ok)))
    expected={(d['parking_id'],n) for d in eligible for n in positive}; actual={(r['depot_id'],r['hotspot_node']) for r in result}
    require(actual==expected and len(result)==len(expected),'Incomplete or duplicate matrix')
    return result

def dump(path,obj): path.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def write_csv(path,rows,meta):
    records=[dict(meta,**r) for r in rows]; require(bool(records),'Empty output');
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0])); w.writeheader(); w.writerows(records)

def read_sources(network,review,base):
    payload={}; verified={}
    with zipfile.ZipFile(network) as nz,zipfile.ZipFile(review) as rz:
        for item in base['source_fingerprints_reported']:
            p=item['path']; z=rz if item['name']=='W3 app.py' else nz
            if z is nz: p=p.removeprefix('revisions/')
            require(z.namelist().count(p)==1,f'Missing or duplicate source: {p}')
            payload[item['name']]=verify(z.read(p),item['sha256'],p); verified[item['name']]=item['sha256']
        for name,h in base['w2_proposed_baseline_sha256'].items():
            p='claude_review_bundle_20261127/W2/'+name
            require(rz.namelist().count(p)==1,f'Missing or duplicate W2 reference: {p}')
            verify(rz.read(p),h,p); verified['W2/'+name]=h
    return payload,verified

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--network-zip',type=Path,required=True); p.add_argument('--review-zip',type=Path,required=True); p.add_argument('--output',type=Path,required=True); args=p.parse_args(argv)
    # A new directory is mandatory; existing outputs are never overwritten.
    args.output.mkdir(parents=True,exist_ok=False)
    status={'adapter_version':VERSION,'network_id':'UM','coverage_policy':POLICY,'simulation_authorised':False,'simulations_executed':0,'source_scope':'supplied archives only','status':'BLOCKED','scenario_status':{}}
    try:
        before={str(x):sha(x.read_bytes()) for x in (args.network_zip,args.review_zip)}
        base=json.loads(verify(Path(__file__).with_name('SOURCE_BASELINE.json').read_bytes(),BASELINE_HASH,'contract baseline'))
        require(base['coverage_policy']==POLICY,'Unexpected coverage policy')
        payload,verified=read_sources(args.network_zip,args.review_zip,base)
        g=load_graph(payload['UM_road_graph.graphml']); require((len(g),g.number_of_edges(),nx.number_strongly_connected_components(g))==(331,717,4),'Graph structure mismatch')
        registry=depots(payload['UM_depot_registry.json'],g,base); eligible=[r for r in registry if r['eligible']]
        for sc in SCENARIOS:
            rows,positive=parse_hotspots(payload[sc+'_hotspot_locations.csv'],g)
            require((len(rows),sum(r['positive'] for r in rows),len(positive))==(244,244,180),'Hotspot counts mismatch')
            pairs=matrix(g,eligible,positive); require(len(pairs)==1080,'Unexpected matrix size')
            groups=defaultdict(list)
            for r in pairs: groups[r['hotspot_node']].append((r['outbound_reachable'],r['return_reachable']))
            blocked=sorted(n for n,pairs2 in groups.items() if not covered(pairs2)); state='BLOCKED' if blocked else 'COVERAGE_PASS_ONLY'
            meta=dict(adapter_version=VERSION,network_id='UM',scenario=sc,coverage_policy=POLICY,status=state,source_fingerprints=json.dumps(verified,sort_keys=True))
            summary=dict(meta,source_fingerprints=verified,source_rows=len(rows),positive_rows=sum(r['positive'] for r in rows),positive_nodes=len(positive),pairs=len(pairs),valid_round_trips=sum(r['same_depot_round_trip'] for r in pairs),covered_nodes=len(positive)-len(blocked),blocked_nodes=blocked,simulation_authorised=False)
            out=args.output/sc; out.mkdir(); dump(out/'source_validation.json',dict(meta,source_fingerprints=verified,source_hashes_verified=len(verified),graph_nodes=len(g),graph_edges=g.number_of_edges(),graph_scc=nx.number_strongly_connected_components(g),networkx_version=nx.__version__))
            write_csv(out/'depot_eligibility.csv',registry,meta); write_csv(out/'hotspot_validation.csv',rows,meta); write_csv(out/'directed_route_matrix.csv',pairs,meta); dump(out/'coverage_summary.json',summary); (out/'preflight_report.txt').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8'); status['scenario_status'][sc]=summary
        require(before=={str(x):sha(x.read_bytes()) for x in (args.network_zip,args.review_zip)},'Source archive changed during preflight')
        status.update(source_archives_unchanged=True,source_hashes_verified=len(verified),reason='Coverage blocker and/or remaining runtime, layout, protocol and approval gates; simulation never authorised by this tool.')
    except Exception as e:
        status.update(error=f'{type(e).__name__}: {e}',reason='Validation failed; partial outputs, if any, are not accepted.')
    dump(args.output/'overall_status.json',status); print(json.dumps({k:v for k,v in status.items() if k!='scenario_status'},indent=2)); return 2

if __name__=='__main__': sys.exit(main())
