"""R18.7 candidate-only audit. Never modifies input archives or launches simulations."""
import argparse,csv,io,json,itertools,math,zipfile,hashlib
from pathlib import Path
from collections import defaultdict,Counter
from decimal import Decimal,localcontext
import networkx as nx
from shapely.geometry import shape,Point
from shapely.ops import transform
from pyproj import Transformer,Geod
from directed_adapter import (read_sources,verify,sha,BASELINE_HASH,SCENARIOS,POLICY,load_graph,depots,parse_hotspots,matrix,require)
from select_depots import evaluate
OLD='5740264791'; NEW='11413936359'; CAT='Academic'
FIELDS=['name','lat','lon','category','demand_weight','node']
def rows(data): return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
def write(path, records):
    with path.open('x',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
def dump(path,o):
    with path.open('x',encoding='utf-8') as f: json.dump(o,f,indent=2,allow_nan=False);f.write('\n')
def sums(rs,key):
    d=defaultdict(Decimal)
    for r in rs: d[r[key]]+=Decimal(r['demand_weight'])
    return dict(d)
def tv(a,b):
    return sum(abs(a.get(k,0)/sum(a.values())-b.get(k,0)/sum(b.values())) for k in set(a)|set(b))/2

def remap(rs,s,g):
    require(len(rs)==244 and len({(r['category'],r['node']) for r in rs})==244,'Source category-node keys mismatch')
    require(all(Decimal(r['demand_weight']).is_finite() and Decimal(r['demand_weight'])>0 for r in rs),'Nonpositive or invalid weights')
    old=[r for r in rs if r['node']==OLD]; new=[r for r in rs if r['node']==NEW and r['category']==CAT]
    require(len(old)==len(new)==1 and old[0]['category']==CAT,'Unexpected collision structure')
    a,b=old[0],new[0]; w=Decimal(a['demand_weight']); v=Decimal(b['demand_weight'])
    require(Decimal(a['lat'])==Decimal(str(g.nodes[OLD]['y'])) and Decimal(a['lon'])==Decimal(str(g.nodes[OLD]['x'])),'Old graph coordinates differ')
    require(Decimal(b['lat'])==Decimal(str(g.nodes[NEW]['y'])) and Decimal(b['lon'])==Decimal(str(g.nodes[NEW]['x'])),'New graph coordinates differ')
    out=[dict(r,demand_weight=str(v+w)) if r is b else dict(r) for r in rs if r is not a]
    require(len(out)==243 and len({(r['category'],r['node']) for r in out})==243,'Candidate keys mismatch')
    require(sums(rs,'category')==sums(out,'category'),'Category mass changed')
    expected=sums(rs,'node'); expected[NEW]+=expected.pop(OLD)
    require(sums(out,'node')==expected,'Node mass changed outside authorised candidate transform')
    require(all(r in out for r in rs if r is not a and r is not b),'Unrelated row changed')
    lineage=[]
    dest={(r['category'],r['node']):i+2 for i,r in enumerate(out)}
    for i,r in enumerate(rs,2):
        k=(r['category'],NEW if r is a else r['node'])
        lineage.append({'scenario':s,'source_csv_line':i,'source_name':r['name'],'source_node':r['node'],'source_category':r['category'],'source_weight':r['demand_weight'],'candidate_csv_line':dest[k],'candidate_node':k[1],'candidate_name':out[dest[k]-2]['name'],'action':'transfer_and_merge' if r is a else 'merge_recipient' if r is b else 'unchanged'})
    return out,lineage,w

def main():
    p=argparse.ArgumentParser();p.add_argument('--network-zip',type=Path,required=True);p.add_argument('--review-zip',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    with localcontext() as ctx:
        ctx.prec=100
        base=json.loads(verify(Path(__file__).with_name('SOURCE_BASELINE.json').read_bytes(),BASELINE_HASH,'contract baseline'))
        original_hashes={str(x):sha(x.read_bytes()) for x in [a.network_zip,a.review_zip]}
        data,verified=read_sources(a.network_zip,a.review_zip,base)
        g=load_graph(data['UM_road_graph.graphml']); require((len(g),g.number_of_edges(),nx.number_strongly_connected_components(g))==(331,717,4),'Graph structure mismatch')
        eligible=[r for r in depots(data['UM_depot_registry.json'],g,base) if r['eligible']];sites={r['network_depot_id']:r['node'] for r in eligible}
        audit=rows(data['UM_feature_snapping_audit.csv']); nonpark=[r for r in audit if r['category']!='Parking'];require(len(nonpark)==604 and all((float(r['snap_distance_m'])<=100)==(r['eligible']=='True') for r in nonpark),'Reconstructed threshold mismatch')
        membership={(r['category'] if r['category'] in ['Academic','Hostel'] else 'Other',r['node']) for r in audit if r['eligible']=='True'}
        require(len(membership)==244,'Category-node membership mismatch')
        links=[r for r in audit if r['node']==OLD and r['eligible']=='True'];require(len(links)==4 and all(r['category']==CAT for r in links),'Unexpected feature lineage')
        features={(f['properties']['element'],str(f['properties']['id'])):f for f in json.loads(data['UM_features.geojson'])['features']}
        point=lambda n: (float(g.nodes[n]['x']),float(g.nodes[n]['y']))
        trans=Transformer.from_crs('EPSG:4326','EPSG:32647',always_xy=True).transform; geod=Geod(ellps='WGS84')
        separation=geod.inv(*point(OLD),*point(NEW))[2]; require(separation<=50,'Candidate outside search radius')
        geometry=[]
        for r in links:
            f=features[(r['osm_element'],r['osm_id'])]; geom=transform(trans,shape(f['geometry'])); require(geom.is_valid and not geom.is_empty,'Invalid feature geometry')
            d=transform(trans,Point(point(NEW))).distance(geom); coord=geod.inv(*point(NEW),float(r['lon']),float(r['lat']))[2]
            require(d<=50 and coord<=100,'Candidate feature tolerance exceeded')
            geometry.append({'name':r['name'],'osm_element':r['osm_element'],'osm_id':r['osm_id'],'original_node':OLD,'candidate_node':NEW,'original_snap_m':r['snap_distance_m'],'candidate_polygon_distance_m':d,'candidate_representative_distance_m':coord,'geometry_margin_m':50-d})
        original={}; proposed={}; lineage=[]; summary=[]; allmatrix=[]; baseline_w={}; candidate_w={}
        for s in SCENARIOS:
            rs=rows(data[s+'_hotspot_locations.csv']);require({(r['category'],r['node']) for r in rs}==membership,'Audit lineage mismatch '+s)
            new,trace,w=remap(rs,s,g); original[s]=sums(rs,'node');proposed[s]=sums(new,'node'); lineage+=trace
            baseline_w[s]={k:float(v) for k,v in original[s].items()};candidate_w[s]={k:float(v) for k,v in proposed[s].items()}
            require((len(original[s]),len(proposed[s]))==(180,179),'Unique nodes mismatch')
            groups=defaultdict(list)
            for i,r in enumerate(new,2): groups[r['node']].append(dict(r,source_csv_line=i))
            m=matrix(g,eligible,groups);require(len(m)==1074 and all(r['same_depot_round_trip'] for r in m),'Unexpected route blocker')
            allmatrix.extend(dict(scenario=s,**r) for r in m)
            summary.append({'scenario':s,'source_rows':len(rs),'candidate_rows':len(new),'source_nodes':len(original[s]),'candidate_nodes':len(proposed[s]),'source_total_weight':str(sum(original[s].values())),'candidate_total_weight':str(sum(proposed[s].values())),'transferred_weight':str(w),'transferred_weight_percent':float(100*w/sum(original[s].values())),'original_to_candidate_pickup_TV':float(tv(original[s],proposed[s])),'valid_round_trips':len(m),'ordered_OD_pairs':179*178})
            # Write only after all preceding in-memory checks for this scenario.
            if s==SCENARIOS[0]: a.output.mkdir(parents=True,exist_ok=False); (a.output/'candidate_inputs').mkdir()
            write(a.output/'candidate_inputs'/f'{s}_hotspot_locations.csv',new)
        for x in summary:
            s=x['scenario'];x['original_TV_vs_nominal']=float(tv(original[s],original['nominal']));x['candidate_TV_vs_nominal']=float(tv(proposed[s],proposed['nominal']))
        old_report,old_rows=evaluate(g,sites,baseline_w);require(old_report['status']=='BLOCKED' and old_report['ranked_count']==0,'Original unexpectedly passes')
        cand_report,cand_rows=evaluate(g,sites,candidate_w);require(cand_report['global_gate_pass'] and cand_report['ranked_count']==20,'Candidate coverage failed')
        require(original_hashes=={str(x):sha(x.read_bytes()) for x in [a.network_zip,a.review_zip]},'Original archives changed')
        write(a.output/'scenario_summary.csv',summary);write(a.output/'feature_geometry.csv',geometry);write(a.output/'source_row_lineage.csv',lineage);write(a.output/'candidate_route_matrix.csv',allmatrix);write(a.output/'hypothetical_depot_scores.csv',cand_rows);dump(a.output/'original_coverage.json',old_report);dump(a.output/'hypothetical_selection.json',cand_report)
        report={'status':'CANDIDATE_STATIC_CHECKS_PASS_REVIEW_REQUIRED','coverage_policy':POLICY,'graph_sha256':verified['UM_road_graph.graphml'],'source_fingerprints':verified,'source_archives_unchanged':True,'candidate_node':NEW,'original_node':OLD,'node_separation_geodesic_m':separation,'candidate_hashes':{p.name:sha(p.read_bytes()) for p in sorted((a.output/'candidate_inputs').glob('*.csv'))},'scenario_summary':summary,'feature_geometry':geometry,'hypothetical_selection':cand_report,'original_inputs_modified':False,'remapping_approved':False,'simulation_authorised':False,'simulation_executed':False,'limits':['Threshold inferred, not recovered generator rule','Geometric distance not physical or legal passenger access','Prior contract explicitly forbids remapping without approval; new reviewed baseline needed','Category-node consolidation preserves exact mass but changes seeded row-based draws and OD support','W4 changes network and directionality, not pure network-only replication']}
        dump(a.output/'report.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
