import json,hashlib,pathlib,numpy as np,pandas as pd
from scipy.sparse import csr_matrix
from s4_nominal_harness import build
D=pathlib.Path(__file__).parent;I=D/'inputs';O=D/'outputs';O.mkdir(exist_ok=True)
h,p=next(iter(json.loads((I/'parameter_sets.json').read_text()).items()));assert hashlib.sha256(json.dumps(p,sort_keys=True,separators=(',',':')).encode()).hexdigest()==h
b=pd.read_csv(I/'job_parameter_bindings.csv');v=pd.read_csv(I/'vehicle_episodes.csv',float_precision='round_trip');l=pd.read_csv(I/'leg_types.csv',float_precision='round_trip');c=pd.read_csv(I/'vehicle_leg_counts.csv');r=pd.read_csv(I/'route_frequencies.csv');jobs={e['id']:e['job'] for e in json.loads((I/'endpoint_table.json').read_text())}
assert len(b)==7248 and b.run_id.is_unique and set(b.run_id)==set(jobs) and b.parameter_sha256.eq(h).all();assert len(v)==86976 and v.groupby('run_id').size().eq(12).all() and not v.duplicated(['run_id','vehicle_id']).any();assert np.array_equal(v.vehicle_episode_id,np.arange(len(v))) and np.array_equal(l.leg_type_id,np.arange(len(l)));assert c['count'].sum()==r['count'].sum()==1650969 and not c.duplicated(['vehicle_episode_id','leg_type_id']).any();assert all((x.network,x.stage,x.soc)==(jobs[x.run_id]['network'],jobs[x.run_id]['stage'],jobs[x.run_id]['soc']) for x in v.itertuples());assert (c['count']>0).all() and c.vehicle_episode_id.between(0,len(v)-1).all() and c.leg_type_id.between(0,len(l)-1).all()
for file in I.glob('graph_*.graphml'):assert hashlib.sha256(file.read_bytes()).hexdigest() in set(r.graph_sha256)
env,eng=build((D/'backend_source.py').read_bytes(),p);f=np.empty((len(l),9));force_err=0;motor=0;total_dist=0;counts=np.bincount(c.leg_type_id,weights=c['count'],minlength=len(l))
for i,row in enumerate(l.itertuples()):
 d=float(row.distance_m);m=float(row.mass_inferred_kg);n=(m-825)/80;assert n==int(n) and 0<=n<=6
 leg=env['_leg'](eng,0,d,m);ph=leg.phases
 if ph:
  a=np.array([x.acceleration for x in ph]);s=np.array([x.speed for x in ph]);ds=np.array([x.distance for x in ph]);tt=np.array([x.duration for x in ph]);force=np.array([x.force for x in ph]);vf=np.array([x.final_speed for x in ph]);tr=1.2*a;drag=.5*1.23*s**2;f0=m*(tr+9.81*.012)+drag
  force_err=max(force_err,float(np.max(abs(f0-force))));mn=750+60*n;mx=1000+100*n;low=tr+9.81*.006;high=tr+9.81*.04;flo=np.minimum(mn*low,mx*low)+.6*drag;fhi=np.maximum(mn*high,mx*high)+1.6*drag;pos=flo>=-1e-10;neg=fhi<=1e-10;assert (pos|neg).all(),(i,a[~(pos|neg)])
  dp=ds[pos].sum();ap=(tr[pos]*ds[pos]).sum();dr=(drag[pos]*ds[pos]).sum();re=(np.maximum(f0,0)*ds).sum()/(.9*3600)+50*tt.sum()/3600;motor+=float(ds[(fhi*np.maximum(s,vf)>3800+1e-6)|(fhi>55*12.49*.95/.2675+1e-6)].sum()*counts[i]);total_dist+=d*counts[i]
 else:dp=ap=dr=re=0
 f[i]=[leg.energy,leg.duration,d,dp,n*dp,ap,n*ap,dr,re]
 if i%10000==0:print('types',i,flush=True)
 eng.leg_cache.clear()
M=csr_matrix((c['count'].to_numpy(),(c.vehicle_episode_id,c.leg_type_id)),shape=(len(v),len(l)));F=M@f;err={k:float(np.max(abs(F[:,j]-v[k]))) for j,k in enumerate(['driving_Wh','moving_s','distance_m'])};err['count']=float(np.max(abs(np.asarray(M.sum(axis=1)).ravel()-v.n_legs)));err['phase_formula']=float(np.max(abs(F[:,0]-F[:,8])));err['force_formula']=force_err;print(err,flush=True);assert max(err.values())<1e-6
v['nondrive_Wh']=v.energy_consumed_Wh-v.driving_Wh;assert v.nondrive_Wh.min()>-1e-6;v['nondrive_Wh']=v.nondrive_Wh.clip(lower=0);balance=float(np.max(abs(v.soc*9000-v.energy_consumed_Wh+v.energy_charged_Wh-v.final_SOC_Wh)));assert balance<1e-6
np.savez_compressed(O/'vehicle_features.npz',features=F);v.to_csv(O/'vehicle_metadata.csv.gz',index=False,compression={'method':'gzip','mtime':0});(O/'S4_reconciliation.json').write_text(json.dumps(dict(status='PASS',runs=len(b),vehicles=len(v),legs=int(c['count'].sum()),types=len(l),parameter_sha256=h,errors=err,pack_balance_error_Wh=balance,upper_corner_nominal_motion_motor_limit_exposure_fraction=motor/total_dist,limitation='fixed nominal motion; upper corner can exceed motor limits'),indent=2)+'\n')
