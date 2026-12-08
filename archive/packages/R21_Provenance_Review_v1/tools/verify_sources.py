#!/usr/bin/env python3
"""Verify archived bytes and record provenance metadata; no simulation or downloads."""
import argparse,csv,hashlib,io,json,xml.etree.ElementTree as ET,zipfile
from pathlib import Path

def sha(b): return hashlib.sha256(b).hexdigest()
def check(ok,msg):
    if not ok: raise ValueError(msg)
def load(b): return json.loads(b)
def get(z,suffix):
    found=[n for n in z.namelist() if n.endswith('/'+suffix)]
    check(len(found)==1, f'Ambiguous or absent member: {suffix}')
    return z.read(found[0])
def graph(b):
    root=ET.fromstring(b); ns={'g':'http://graphml.graphdrawing.org/xmlns'}
    keys={k.attrib['id']:k.attrib.get('attr.name') for k in root.findall('g:key',ns)}
    g=root.find('g:graph',ns)
    return {'metadata':{keys[d.attrib['key']]:d.text for d in g.findall('g:data',ns)},'edge_default':g.attrib['edgedefault'],'nodes':len(g.findall('g:node',ns)),'edges':len(g.findall('g:edge',ns))}
def verify(c2,um,report):
    report_bytes=report.read_bytes(); r=load(report_bytes)
    check(sha(report_bytes)=='b0ecbf46811b280fffc272ae99d9019cc2ea2486eb16ab9b5f3a26cfd473bbab','R20 report fingerprint')
    check(r['status']=='R20_VM_INVENTORY_PASS' and not r['job_gaps'] and not r['protected_gaps'] and r['protected']=={'match':1090},'R20 audit status')
    out={'status':'R21_ARCHIVED_PROVENANCE_VERIFIED_PUBLIC_RELEASE_PENDING','r20_report_sha256':sha(report_bytes),'new_simulations':0,'public_release_authorised':False,'utp':{},'um':{}}
    with zipfile.ZipFile(c2) as z:
        m=load(get(z,'W2/inputs/source_manifest.json')); matched={}
        for name,expected in m['original_source_sha256'].items():
            actual=sha(get(z,'W2/nominal/'+name)); check(actual==expected,name); matched[name]=actual
        u=out['utp'];u['source_hashes']=matched;u['graph']=graph(get(z,'W2/nominal/utp_graph.graphml'))
        rows=list(csv.DictReader(io.StringIO(get(z,'W2/nominal/hotspot_locations.csv').decode())))
        positive=[r for r in rows if r['demand_weight'] and float(r['demand_weight'])>0];u['nominal_hotspots']={'rows':len(rows),'positive_rows':len(positive),'positive_nodes':len({r['node'] for r in positive}),'total_positive_weight':sum(float(r['demand_weight']) for r in positive),'blank_weight_rows':sum(not r['demand_weight'] for r in rows)}
        u['runtime_undirected_conversion_documented']='ox.convert.to_undirected(loaded_graph)' in get(z,'W2/nominal/app.py').decode()
        u['acquisition_query_and_hotspot_generator_verified']=False
        out['energy_source_decision_sha256']=sha(get(z,'W1/SOURCE_DECISION.md'))
    with zipfile.ZipFile(um) as z:
        u=out['um'];matched={}
        for name,filename,key in [('boundary_manifest.json','UM_boundary_response.json','boundary_sha256'),('graph_manifest.json','UM_road_graph.graphml','graph_sha256'),('feature_manifest.json','UM_features.geojson','features_sha256')]:
            m=load(get(z,name));actual=sha(get(z,filename));check(actual==m[key],filename);matched[filename]=actual;u[name]=m
        m=load(get(z,'derived_manifest.json'));u['derived_manifest']=m
        for filename,expected in {**m['files'],'UM_feature_snapping_audit.csv':m['source_audit_sha256']}.items():
            actual=sha(get(z,filename));check(actual==expected,filename);matched[filename]=actual
        u['source_hashes']=matched;u['graph']=graph(get(z,'UM_road_graph.graphml'))
        u['boundary_licence_notice']=load(get(z,'UM_boundary_response.json'))[0]['licence']
        u['overpass_cache']=[{'member':n,'sha256':sha(z.read(n)),'elements':len(load(z.read(n))['elements']),'osm3s':load(z.read(n))['osm3s']} for n in z.namelist() if '/overpass_cache/' in n and n.endswith('.json')]
        check(len(u['overpass_cache'])==2,'cache count');u['exact_original_query_verified']=False
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--c2',type=Path,required=True);p.add_argument('--um',type=Path,required=True);p.add_argument('--r20',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();result=verify(a.c2,a.um,a.r20)
    with a.output.open('x') as f:json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
    print(result['status'], 'UTP source hashes:',len(result['utp']['source_hashes']),'UM source hashes:',len(result['um']['source_hashes']))
