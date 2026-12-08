"""Independent completed-and-inactive campaign analysis; no simulations."""
import argparse
import fcntl
import math
import json
import numpy as np
from scipy.stats import t
import runner as r
import energy_model as em

FIELDS=('unserved_per_100','unserved_requests','completed_requests','waiting_s','queue_vehicle_s_per_100_requests','shutdown_events','recovery_events','shutdown_vehicle_s','shutdown_fleet_time_percent','terminal_shutdown_percent','parked_load_shed_Wh','total_distance_km','productive_distance_km','total_energy_consumed_Wh','total_energy_charged_Wh','total_grid_import_Wh','minimum_fleet_SOC_Wh','positive_charge_sessions','positive_charge_sessions_endpoint_above_80pct')
N=64
SLOTS=[(n,e,c) for cond,models in em.CONDITIONS.items() for n in [r.CONDITIONS[cond]['requests']] for e in models for c in r.CELLS]

def interval(x,family):
    x=np.asarray(x,dtype=float); r.need(x.shape==(N,) and np.isfinite(x).all(),'Invalid matched contrast')
    mean=float(x.mean()); sd=float(x.std(ddof=1)); se=sd/math.sqrt(N); half=float(t.ppf(1-.05/(2*family),N-1)*se)
    return dict(mean=mean,sd=sd,se=se,lower=mean-half,upper=mean+half,n_seeds=N,family_size=family)

def compute(a):
    r.need(a.shape==(24,N,3,2,len(FIELDS)) and np.isfinite(a).all(),'Incomplete/nonfinite inputs')
    m=a.mean(axis=(2,3))
    def y(e,c,n,f=FIELDS[0]): return m[SLOTS.index((n,e,c)),:,FIELDS.index(f)]
    def dA(e,n=150,f=FIELDS[0]): return y(e,'A_balanced',n,f)-y(e,'A',n,f)
    def dB(e,n=150): return y(e,'B',n)-y(e,'B_unequal',n)
    def b(e,n=150): return y(e,'B',n)-y(e,'A',n)
    d0,d1,d2,d3=[dA(e) for e in em.MODELS]
    q0,q3=dA('E0',100),dA('E3',100)
    families={
        'primary':{'dA(E3,150)':d3},
        'energy_sensitivity':{'dA(E0,150)':d0,'dA(E1,150)':d1,'dA(E2,150)':d2,'dA(E3)-dA(E0)':d3-d0,'dA(E1)-dA(E0)':d1-d0,'dA(E2)-dA(E0)':d2-d0,'dA energy interaction':d3-d1-d2+d0},
        'site_total':{'dB(E0)':dB('E0'),'dB(E3)':dB('E3'),'dB(E3)-dB(E0)':dB('E3')-dB('E0'),'b(E0)':b('E0'),'b(E3)':b('E3'),'b(E3)-b(E0)':b('E3')-b('E0')},
        'operational':{f'{f}: dA({e})':dA(e,150,f) for f in ('queue_vehicle_s_per_100_requests','shutdown_fleet_time_percent') for e in em.MODELS},
        'operating_point':{'dA(E0,100)':q0,'dA(E3,100)':q3,'dA(E3,100)-dA(E0,100)':q3-q0,'dA(E0,150)-dA(E0,100)':d0-q0,'dA(E3,150)-dA(E3,100)':d3-q3,'energy-by-demand difference':(d3-q3)-(d0-q0)}
    }
    expected={'primary':1,'energy_sensitivity':7,'site_total':6,'operational':8,'operating_point':6}
    r.need({k:len(v) for k,v in families.items()}==expected,'Inference family mismatch')
    out={k:{name:interval(x,len(v)) for name,x in v.items()} for k,v in families.items()}
    primary=out['primary']['dA(E3,150)'];primary['decision']='retained_direction' if primary['upper']<0 else 'reversal' if primary['lower']>0 else 'inconclusive'
    rng=np.random.Generator(np.random.PCG64(20261122)); indices=rng.integers(0,N,size=(10000,N))
    supplementary={}
    for name,x in families['operating_point'].items():
        lo,hi=np.percentile(x[indices].mean(axis=1),[2.5,97.5]); eps=1e-12
        supplementary[name]={'negative':int((x < -eps).sum()),'zero':int((np.abs(x)<=eps).sum()),'positive':int((x>eps).sum()),'bootstrap_lower':float(lo),'bootstrap_upper':float(hi),'resamples':10000,'descriptive_only':True}
    absolute=[]; seed_means=[]
    for j,(n,e,c) in enumerate(SLOTS):
        vals=m[j]
        for i in range(N): seed_means.append(dict(requests=n,model=e,layout=c,index=i,**dict(zip(FIELDS,map(float,vals[i])))))
        absolute.append(dict(requests=n,model=e,layout=c,scenario='equal_average',algorithm='equal_average',**dict(zip(FIELDS,map(float,vals.mean(axis=0))))))
        for si,s in enumerate(r.SCENARIOS):
            for ai,p in enumerate(r.ALGORITHMS): absolute.append(dict(requests=n,model=e,layout=c,scenario=s,algorithm=p,**dict(zip(FIELDS,map(float,a[j,:,si,ai,:].mean(axis=0))))))
    return {'intervals':out,'operating_point_descriptive_bootstrap_and_signs':supplementary,'absolute_means':absolute,'seed_means':seed_means,'separate_families':True}

def run():
    base=r.BASE
    with (base/'execution.lock').open('rb') as lock,(base/'worker.lock').open('rb') as worker:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(worker,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=r.checked(); complete=r.read(base/'completion_receipt.json')
        files=sorted((base/'receipts').glob('*.json'))
        r.need(complete['protocol_sha256']==r.sha(base/'protocol.json') and complete['completed_runs']==r.TOTAL and len(files)==r.TOTAL and {f.name:r.sha(f) for f in files}==complete['receipt_hashes'],'Incomplete or changed campaign')
        a=np.full((24,N,3,2,len(FIELDS)),np.nan); matched={};seen=set();paths=set()
        for f in files:
            i=r.accept(f,p,matched);r.need(i not in seen,'Duplicate receipt');seen.add(i)
            receipt=r.read(f); j=receipt['job']; x=receipt['record'];paths.add(x['results_dir'])
            if j['phase']=='replay':continue
            idx=(SLOTS.index((x['requests'],j['model'],j['cell'])),j['index'],r.SCENARIOS.index(j['scenario']),r.ALGORITHMS.index(j['algorithm']))
            r.need(np.isnan(a[idx]).all(),'Duplicate inference run');a[idx]=[x[k] for k in FIELDS]
        actual={str(q.resolve()) for s in r.SCENARIOS for q in (base/s/'results').iterdir()}
        r.need(seen==set(range(r.TOTAL)) and len(paths)==r.TOTAL and paths==actual,'Missing/unreceipted raw output')
        result=compute(a);result.update(protocol_sha256=r.sha(base/'protocol.json'),completion_receipt_sha256=r.sha(base/'completion_receipt.json'),analysis_plan=p['analysis_plan'],charge_region_limit='No complete SOC exposure inference from sampled snapshots; full traces retained for audit')
        r.durable(base/'final_analysis_v1.json',result)
        print(json.dumps(result['intervals']['primary'],indent=2));print('ANALYSIS COMPLETE')

def self_test():
    a=np.zeros((24,N,3,2,len(FIELDS)))
    for n,e,c in SLOTS:
        j=SLOTS.index((n,e,c)); a[j,:,:,:,0]=2 if c in ('A','B_unequal') else 1
    out=compute(a);r.need(out['intervals']['primary']['dA(E3,150)']['mean']==-1,'Wrong primary sign')
    r.need(sum(map(len,out['intervals'].values()))==28,'Wrong interval count')
    r.need(len(out['seed_means'])==24*64 and len(out['absolute_means'])==24*7,'Wrong reporting shape')
    r.need(out['operating_point_descriptive_bootstrap_and_signs']['dA(E0,100)']['negative']==64,'Sign count')
    r.need(out['intervals']['operating_point']['energy-by-demand difference']['mean']==0,'Interaction')
    a[0,0,0,0,0]=np.nan
    try:compute(a)
    except RuntimeError:pass
    else:raise RuntimeError('Missing data accepted')
    print('PASS synthetic analysis: 28 intervals, paired signs/bootstrap, completeness')

if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--self-test',action='store_true');g.add_argument('--run',action='store_true');a=p.parse_args();self_test() if a.self_test else run()
