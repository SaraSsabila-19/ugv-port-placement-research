#!/usr/bin/env python3
"""Offline verification only. Never calls a runner or writes campaign files."""
import sys, hashlib, json, zipfile, math, collections
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
name=sys.argv[1]; base=ROOT/'campaigns'/name
sys.dont_write_bytecode=True
sys.path.insert(0,str(base))
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda n:json.loads((base/n).read_bytes())
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
p=read('protocol.json');c=read('completion_receipt.json');a=read('final_analysis_v1.json');ph=sha((base/'protocol.json').read_bytes())
require(ph==c['protocol_sha256']==a['protocol_sha256']==read('protocol_checksum.json')['sha256'],'protocol chain')
require(sha((base/'completion_receipt.json').read_bytes())==a['completion_receipt_sha256'],'completion chain')
require(p['analysis_plan']==a['analysis_plan']==read('analysis_plan.json'),'analysis plan')
for rel,digest in p['fingerprints'].items():require(sha((base/rel).read_bytes())==digest,rel)
import analyze as an
if name=='W1': shape=(24,64,3,2,len(an.FIELDS))
else: shape=(len(an.CELLS),len(p['trial_seeds']),3,2,len(an.FIELDS))
arr=np.full(shape,np.nan); counts=collections.Counter(); paired={}; raw_refs=0; run_paths=set()
with zipfile.ZipFile(base/'receipts.zip') as z:
 names=[x for x in z.namelist() if x.endswith('.json')]; expected={f'{i:04d}.json' for i in range(len(p['jobs']))}
 require(len(names)==len(expected) and set(names)==expected==set(c['receipt_hashes']) and c['completed_runs']==len(expected),'receipt completeness')
 for i,j in enumerate(p['jobs']):
  n=f'{i:04d}.json';b=z.read(n);require(sha(b)==c['receipt_hashes'][n],n);r=json.loads(b);x=r['record'];require(r['job_number']==i and r['job']==j and r['protocol_sha256']==ph,n+' identity')
  replay=j['phase']=='replay';pool=(p['replay_seeds'] if name=='Stress' else p['replay_seed_pools'][j['condition']]) if replay else p['trial_seeds']
  require(x['trial_seed']==pool[j['index']],n+' seed');require(x['completed_requests']+x['unserved_requests']==x['requests'],n+' counts')
  key=(j['phase'],j['condition'],j['scenario'],j['index']);canon=x['canonical_sha256'];require(paired.setdefault(key,canon)==canon,n+' canonical pairing')
  require(x['results_dir'] not in run_paths,n+' duplicate result path');run_paths.add(x['results_dir']);ac=r['archive_checksums'];raw_refs+=len(ac)
  require(ac.get(x['results_dir']+'/backend_source.py')==p['fingerprints'][j['scenario']+'/app.py'],n+' backend fingerprint')
  counts[j['phase']]+=1
  if replay:continue
  slot=an.SLOTS.index((x['requests'],j['model'],j['cell'])) if name=='W1' else an.CELLS.index(j['cell'])
  idx=(slot,j['index'],['nominal','academic','hostel'].index(j['scenario']),['greedy','hungarian'].index(j['algorithm']))
  require(np.isnan(arr[idx]).all(),n+' duplicate cell');arr[idx]=[x[k] for k in an.FIELDS]
require(np.isfinite(arr).all(),'complete inference grid')
result=an.compute(arr)
# Reproduce all returned numeric and categorical results, ignoring only separately added linkage fields.
metrics={'numeric_values':0,'max_abs_difference':0.0}
def compare(x,y,path=''):
 if isinstance(x,dict):
  require(isinstance(y,dict) and x.keys()<=y.keys(),path+' keys')
  for k,v in x.items():compare(v,y[k],path+'/'+k)
 elif isinstance(x,(list,tuple)):
  require(isinstance(y,list) and len(x)==len(y),path+' length')
  for i,(u,v) in enumerate(zip(x,y)):compare(u,v,path+'/'+str(i))
 elif isinstance(x,(int,float)) and not isinstance(x,bool):
  require(isinstance(y,(int,float)) and math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-8),path+f' numeric {x} vs {y}')
  metrics['numeric_values']+=1;metrics['max_abs_difference']=max(metrics['max_abs_difference'],abs(x-y))
 else:require(x==y,path+' value')
compare(result,a)
print(json.dumps(dict(campaign=name,protocol_sha256=ph,fingerprints=len(p['fingerprints']),receipts=len(p['jobs']),fresh=counts['extension'],replay=counts['replay'],canonical_groups=len(paired),raw_checksum_entries_not_rehashed=raw_refs,analysis_recomputed=True,**metrics)))
