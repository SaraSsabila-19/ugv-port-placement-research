"""Review-only input boundary. No simulator import, activation, or input writes."""
import hashlib, json, math, re
from pathlib import Path
from itertools import combinations
import networkx as nx
from shapely import wkt
from directed_adapter import Blocked, require, sha, load_graph, depots, parse_hotspots

HERE=Path(__file__).resolve().parent

def strict_json(data):
    def pairs(items):
        out={}
        for k,v in items:
            require(k not in out, f'Duplicate JSON key: {k}')
            out[k]=v
        return out
    return json.loads(data,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(Blocked(f'Invalid constant {x}')))

def profile(network,scenario):
    profiles=strict_json((HERE/'profiles.json').read_bytes())['profiles']
    key=f'{network}:{scenario}'
    require(key in profiles,'Unknown network/scenario')
    return profiles[key]

def config(network,scenario):
    return dict(schema_version=1, **profile(network,scenario))

def validate_config(cfg):
    require(isinstance(cfg,dict) and type(cfg.get('schema_version')) is int and cfg['schema_version']==1,'Unsupported config schema')
    require(cfg==config(cfg.get('network_id'),cfg.get('scenario')),'Configuration differs from reviewed profile; new version required')
    return cfg

def verified_bytes(root,spec):
    root=Path(root).resolve(strict=True)
    rel=Path(spec['path']); require(not rel.is_absolute() and '..' not in rel.parts,'Unsafe input path')
    p=root/rel
    require(p.resolve(strict=True).is_relative_to(root),'Input escapes root')
    require(p.is_file(),'Input not a regular file')
    b=p.read_bytes(); require(sha(b)==spec['sha256'],f'Input hash mismatch: {rel}')
    return b

def legacy_check(cfg,kind,data,filename):
    validate_config(cfg)
    require(cfg['network_id']=='UTP','UM runtime activation is blocked')
    spec=cfg[kind]
    require(Path(filename).name==spec['path'] and sha(data)==spec['sha256'],f'Legacy {kind} identity mismatch')

def runtime_graph(g):
    # Copy only; retain original source IDs and all original edges/keys.
    mapping={}
    for n,d in g.nodes(data=True):
        require(isinstance(n,str) and re.fullmatch(r'[1-9][0-9]*',n) is not None,'Noncanonical source node ID')
        i=int(n); require(str(i)==n,'Nonreversible node ID'); mapping[n]=i
        x,y=float(d['x']),float(d['y']); require(math.isfinite(x) and math.isfinite(y) and -180<=x<=180 and -90<=y<=90,'Invalid coordinates')
    require(len(set(mapping.values()))==len(g),'Node ID collision')
    out=nx.relabel_nodes(g,mapping,copy=True)
    for n,i in mapping.items():
        out.nodes[i].update(source_node_id=n,x=float(g.nodes[n]['x']),y=float(g.nodes[n]['y']))
    for u,v,k,d in out.edges(keys=True,data=True):
        if 'geometry' in d:
            geom=wkt.loads(d['geometry']) if isinstance(d['geometry'],str) else d['geometry']
            require(geom.geom_type=='LineString' and not geom.is_empty and geom.is_valid and all(math.isfinite(x) for pt in geom.coords for x in pt),'Invalid edge geometry')
            d['geometry']=geom
    require(set(out.edges(keys=True))=={(mapping[u],mapping[v],k) for u,v,k in g.edges(keys=True)},'Edge identity changed')
    return out,mapping

def prepare(cfg,root):
    validate_config(cfg)
    raw={k:verified_bytes(root,cfg[k]) for k in ('graph','hotspots')}
    identity={'network_id':cfg['network_id'],'scenario':cfg['scenario'],'routing_mode':cfg['routing_mode'],'config_sha256':sha(json.dumps(cfg,sort_keys=True,separators=(',',':')).encode()),'input_sha256':{k:sha(v) for k,v in raw.items()},'role_ids':cfg['role_ids'],'simulation_authorised':False}
    if cfg['network_id']=='UTP':
        return dict(identity=identity,status='LEGACY_INPUTS_VERIFIED_REPLAY_PENDING',registry_count=len(strict_json((HERE/'profiles.json').read_bytes())['legacy_registry_from_w2_ast']))
    raw['registry']=verified_bytes(root,cfg['registry']); identity['input_sha256']['registry']=sha(raw['registry'])
    g=load_graph(raw['graph']); reg=depots(raw['registry'],g,strict_json((HERE/'SOURCE_BASELINE.json').read_bytes())); rows,positive=parse_hotspots(raw['hotspots'],g)
    require(len(rows)==244 and len(positive)==180,'Hotspot count differs'); converted,mapping=runtime_graph(g)
    eligible=[r for r in reg if r['eligible']]; catalog=[dict(r,source_node_id=r['node'],node=mapping[r['node']],parking=[r['lat'],r['lon']]) for r in eligible]
    reach={n:nx.descendants(g,n)|{n} for n in set(positive)|{d['node'] for d in eligible}}
    blocked=sorted(n for n in positive if not any(n in reach[d['node']] and d['node'] in reach[n] for d in eligible))
    od_missing=sum(v not in reach[u] for u in positive for v in positive if u!=v)
    return dict(identity=identity,status='BLOCKED',blocked_hotspots=blocked,unreachable_ordered_od_pairs=od_missing,registry_count=len(reg),eligible_catalog=catalog,hotspot_rows=len(rows),positive_nodes=len(positive),runtime_graph_nodes=len(converted),runtime_graph_edges=converted.number_of_edges(),geometry_edges=sum('geometry' in d for _,_,d in converted.edges(data=True)),node_id_map=mapping,blockers=['UM_RUNTIME_NOT_ENABLED','ROLE_MAPPING_NOT_APPROVED']+(['HOTSPOT_COVERAGE_FAILED'] if blocked else [])+(['OD_SUPPORT_FAILED'] if od_missing else []))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('--network',choices=['UTP','UM'],required=True);p.add_argument('--scenario',choices=['nominal','academic','hostel'],required=True);p.add_argument('--input-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    root=a.input_root.resolve(strict=True); out=a.output.resolve();require(not out.is_relative_to(root),'Output must be outside input root')
    result=prepare(config(a.network,a.scenario),root)
    with a.output.open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(result['status'])
    raise SystemExit(2 if result['status']=='BLOCKED' else 0)
