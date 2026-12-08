"""W2 completed-campaign analysis; all contrasts paired by fresh seed."""
import argparse
import fcntl
import json
import math
import numpy as np
from scipy.stats import t
import runner as r
import placement as d

CELLS=list(d.CELLS)
FIELDS=('unserved_per_100','unserved_requests','completed_requests','waiting_s','queue_vehicle_s_per_100_requests','shutdown_fleet_time_percent','shutdown_events','recovery_events','shutdown_vehicle_s','terminal_shutdown_percent','parked_load_shed_Wh','total_distance_km','productive_distance_km','total_energy_consumed_Wh','total_energy_charged_Wh','total_grid_import_Wh','minimum_fleet_SOC_Wh')+tuple(f'{s}_{k}' for s in d.SITES for k in ('queue_vehicle_s_per_100_requests','home_cohort_completed'))
N=d.N

def interval(x,family):
    x=np.asarray(x,dtype=float);r.need(x.shape==(N,) and np.isfinite(x).all(),'Incomplete seed contrast')
    mean=float(x.mean());sd=float(x.std(ddof=1));se=sd/math.sqrt(N);h=float(t.ppf(1-.05/(2*family),N-1)*se)
    return dict(mean=mean,sd=sd,se=se,lower=mean-h,upper=mean+h,n_seeds=N,family_size=family)

def compute(a):
    r.need(a.shape==(4,N,3,2,len(FIELDS)) and np.isfinite(a).all(),'Incomplete/nonfinite seed blocks')
    m=a.mean(axis=(2,3))
    def contrasts(f):
        u,e,p,b=m[:,:,FIELDS.index(f)]
        de=e-u;dp=b-p
        return {'port_at_equal_fleet':de,'port_at_unequal_fleet':dp,'placement_at_unequal_ports':p-u,'placement_at_balanced_ports':b-e,'interaction':dp-de}
    c=contrasts(FIELDS[0]); families={
        'primary':{'interaction':c['interaction']},
        'service_secondary':{k:v for k,v in c.items() if k!='interaction'},
        'operational':{f'{f}:{k}':v for f in ('queue_vehicle_s_per_100_requests','shutdown_fleet_time_percent') for k,v in contrasts(f).items() if k in ('port_at_equal_fleet','port_at_unequal_fleet','interaction')},
    }
    r.need({k:len(v) for k,v in families.items()}=={'primary':1,'service_secondary':4,'operational':6},'Incorrect planned families')
    out={k:{name:interval(x,len(v)) for name,x in v.items()} for k,v in families.items()}
    x=out['primary']['interaction'];x['decision']='positive_interaction' if x['lower']>0 else 'negative_interaction' if x['upper']<0 else 'inconclusive'
    absolute=[];seed_means=[]
    for j,cell in enumerate(CELLS):
        for i in range(N):seed_means.append(dict(cell=cell,index=i,**dict(zip(FIELDS,map(float,m[j,i])))))
        absolute.append(dict(cell=cell,scenario='equal_average',algorithm='equal_average',**dict(zip(FIELDS,map(float,m[j].mean(axis=0))))))
        for si,s in enumerate(d.SCENARIOS):
            for ai,p in enumerate(d.ALGORITHMS):absolute.append(dict(cell=cell,scenario=s,algorithm=p,**dict(zip(FIELDS,map(float,a[j,:,si,ai,:].mean(axis=0))))))
    rng=np.random.Generator(np.random.PCG64(20261123));indices=rng.integers(0,N,size=(10000,N));supplementary={}
    for name,x in c.items():
        lo,hi=np.percentile(x[indices].mean(axis=1),[2.5,97.5]);eps=1e-12
        supplementary[name]={'negative':int((x < -eps).sum()),'zero':int((np.abs(x)<=eps).sum()),'positive':int((x>eps).sum()),'bootstrap_lower':float(lo),'bootstrap_upper':float(hi),'resamples':10000,'descriptive_only':True}
    return {'intervals':out,'absolute_means':absolute,'seed_means':seed_means,'descriptive_service_bootstrap_and_signs':supplementary,'separate_families':True}

def run():
    base=r.BASE
    with (base/'execution.lock').open('rb') as lock,(base/'worker.lock').open('rb') as worker:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(worker,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=r.checked();complete=r.read(base/'completion_receipt.json');files=sorted((base/'receipts').glob('*.json'))
        r.need(complete['protocol_sha256']==r.sha(base/'protocol.json') and complete['completed_runs']==r.TOTAL and len(files)==r.TOTAL and {f.name:r.sha(f) for f in files}==complete['receipt_hashes'],'Incomplete or changed campaign')
        a=np.full((4,N,3,2,len(FIELDS)),np.nan);matched={};seen=set();paths=set()
        for f in files:
            i=r.accept(f,p,matched);r.need(i not in seen,'Duplicate receipt');seen.add(i)
            receipt=r.read(f);j=receipt['job'];x=receipt['record'];paths.add(x['results_dir'])
            if j['phase']=='replay':continue
            idx=(CELLS.index(j['cell']),j['index'],d.SCENARIOS.index(j['scenario']),d.ALGORITHMS.index(j['algorithm']))
            r.need(np.isnan(a[idx]).all(),'Duplicate inference run');a[idx]=[x[k] for k in FIELDS]
        actual={str(q.resolve()) for s in r.SCENARIOS for q in (base/s/'results').iterdir()}
        r.need(seen==set(range(r.TOTAL)) and len(paths)==r.TOTAL and paths==actual,'Unreceipted/missing raw output')
        result=compute(a);result.update(protocol_sha256=r.sha(base/'protocol.json'),completion_receipt_sha256=r.sha(base/'completion_receipt.json'),analysis_plan=p['analysis_plan'])
        r.durable(base/'final_analysis_v1.json',result)
        print(json.dumps(result['intervals'],indent=2));print('ANALYSIS COMPLETE: '+str(base/'final_analysis_v1.json'))

def self_test():
    a=np.zeros((4,N,3,2,len(FIELDS)))
    a[:,:,:,:,0]=np.array([20.,18.,17.,16.])[:,None,None,None]
    out=compute(a);q=out['intervals'];r.need(q['primary']['interaction']['mean']==1 and q['primary']['interaction']['decision']=='positive_interaction','Wrong interaction')
    r.need(q['service_secondary']['port_at_equal_fleet']['mean']==-2 and q['service_secondary']['port_at_unequal_fleet']['mean']==-1,'Wrong port effect')
    r.need(q['service_secondary']['placement_at_unequal_ports']['mean']==-3 and q['service_secondary']['placement_at_balanced_ports']['mean']==-2,'Wrong fleet effect')
    r.need(sum(map(len,q.values()))==11 and len(out['seed_means'])==512 and len(out['absolute_means'])==28,'Wrong report shape')
    r.need(out['descriptive_service_bootstrap_and_signs']['interaction']['positive']==N,'Wrong sign count')
    a[0,0,0,0,0]=np.nan
    try:compute(a)
    except RuntimeError:pass
    else:raise RuntimeError('Missing data accepted')
    print('PASS synthetic W2 analysis: 11 planned intervals, pairings, signs/bootstrap, completeness')

if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--self-test',action='store_true');g.add_argument('--run',action='store_true');a=p.parse_args();self_test() if a.self_test else run()
