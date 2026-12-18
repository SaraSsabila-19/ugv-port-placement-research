#!/usr/bin/env python3
"""Only replay the archived pure stop-to-stop energy calculation, not fleet simulations.
Source SHA checked, extract only four pure functions and two dataclasses + _leg via AST.
"""
import argparse, ast, collections, csv, functools, gzip, hashlib, json, math, pathlib, types, zipfile, dataclasses
from dataclasses import dataclass
from functools import lru_cache
P=pathlib.Path
EXPECTED='86b01604443978687e8b4f01c4643f8239635cd529b3dd98d0c4ede051711f62'
def build(source,parameters):
    assert hashlib.sha256(source).hexdigest()==EXPECTED
    tree=ast.parse(source);names={'calculate_driving_energy_Wh','_motion_static_data','calculate_motion_step','calculate_stop_motion_step','Motion','Leg'};chosen=[n for n in tree.body if getattr(n,'name',None) in names];assert len(chosen)==6
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='SharedRideEngine');chosen.append(next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_leg'))
    env=dict(parameters,math=math,dataclass=dataclass,lru_cache=lru_cache);exec(compile(ast.Module(body=chosen,type_ignores=[]),'<verified pure source>','exec'),env)
    b=types.SimpleNamespace(**env);b.shortest_path=lambda u,v:[u,v] if u!=v else [u];b.safe_edge_data=lambda u,v:{'length':float(v)};eng=types.SimpleNamespace(b=b,leg_cache=collections.OrderedDict());return env,eng

def main():
    a=argparse.ArgumentParser();a.add_argument('--tables',type=P,required=True);a.add_argument('--source',type=P,required=True);a.add_argument('--out',type=P,required=True);q=a.parse_args();assert not q.out.exists();q.out.mkdir(parents=True)
    source=q.source.read_bytes()
    with gzip.open(q.tables/'jobs.csv.gz','rt') as f: job=next(csv.DictReader(f));params=json.loads(job['parameters_json'])
    env,eng=build(source,params);cache={};n=0;bad=0;max_e=0.;max_t=0.;bad_examples=[];rows=[]
    with gzip.open(q.tables/'legs.csv.gz','rt') as f:
        for r in csv.DictReader(f):
            d=float(r['distance_m']);m=float(r['mass_inferred_kg']);key=(d,m);n+=1
            if key not in cache:
                leg=env['_leg'](eng,0,d,m);cache[key]=(leg.energy,leg.duration)
            e,t=cache[key];de=abs(e-float(r['executed_driving_energy_Wh']));dt=abs(t-float(r['executed_duration_s']));max_e=max(max_e,de);max_t=max(max_t,dt)
            if de>1e-6 or dt>1e-6:
                bad+=1
                if len(bad_examples)<20:bad_examples.append(dict(run_id=r['run_id'],leg=r['leg_index'],distance_m=d,mass=m,energy_error=de,duration_error=dt))
    result=dict(status='PASS' if bad==0 else 'FAIL_REPLAY_GATE',n_legs=n,unique_distance_mass=len(cache),bad_legs=bad,max_energy_error_Wh=max_e,max_duration_error_s=max_t,source_sha256=EXPECTED,examples=bad_examples,limitation='Nominal isolated leg calculation only. Does not validate vehicle physics or replay fleet control.')
    (q.out/'nominal_harness.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    if bad:raise SystemExit(2)
if __name__=='__main__':main()
