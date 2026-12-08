"""Frozen paired-seed analysis for completed inactive stress factorial campaign."""
import argparse
import fcntl
import json
import math
from pathlib import Path
import numpy as np
from scipy.stats import t
import runner

BASE = Path(__file__).resolve().parent
FIELDS = ['unserved_per_100','queue_vehicle_s_per_100_requests','shutdown_fleet_time_percent','terminal_shutdown_percent','waiting_s']
CELLS = list(runner.CELLS)
STEPS = {'A_balanced-A':{'A_balanced':1,'A':-1}, 'B-A_balanced':{'B':1,'A_balanced':-1}, 'interaction':{'B':1,'B_unequal':-1,'A_balanced':-1,'A':1}, 'B-A':{'B':1,'A':-1}}

def interval(x, family):
    x=np.asarray(x,dtype=float); assert x.shape==(128,) and np.isfinite(x).all()
    mean=float(x.mean()); sd=float(x.std(ddof=1)); half=float(t.ppf(1-0.05/(2*family),127)*sd/math.sqrt(128))
    return {'mean':mean,'sd':sd,'lower':mean-half,'upper':mean+half,'family_size':family,'n_seeds':128}

def compute(array):
    # array is cell by seed by scenario by policy by endpoint.
    assert array.shape==(5,128,3,2,5) and np.isfinite(array).all()
    per_seed=array.mean(axis=(2,3))
    def contrast(field, step):
        return sum(weight*per_seed[CELLS.index(cell),:,FIELDS.index(field)] for cell,weight in STEPS[step].items())
    primary=interval(contrast(FIELDS[0],'B-A'),1)
    primary['decision']='replicated_original_direction' if primary['upper']<0 else 'opposite_direction' if primary['lower']>0 else 'inconclusive'
    secondary={s:interval(contrast(FIELDS[0],s),2) for s in ('A_balanced-A','B-A_balanced')}
    mechanisms={FIELDS[0]+':interaction':interval(contrast(FIELDS[0],'interaction'),7)}
    for field in FIELDS[1:3]:
        for step in ('A_balanced-A','B-A_balanced','interaction'):
            mechanisms[field+':'+step]=interval(contrast(field,step),7)
    assert np.allclose(contrast(FIELDS[0],'A_balanced-A')+contrast(FIELDS[0],'B-A_balanced'),contrast(FIELDS[0],'B-A'),rtol=0,atol=1e-12)
    by_scenario=array.mean(axis=(1,3)); grand=per_seed.mean(axis=1)
    descriptive=[]
    for cell in CELLS:
        j=CELLS.index(cell)
        for scenario,means in zip(runner.SCENARIOS+['scenario_average'],list(by_scenario[j])+[grand[j]]):
            descriptive.append({'cell':cell,'scenario':scenario,**{k:float(v) for k,v in zip(FIELDS,means)}})
    d2={cell:{field:float(grand[CELLS.index(cell),i]-grand[CELLS.index('D2'),i]) for i,field in enumerate(FIELDS)} for cell in CELLS if cell!='D2'}
    other_steps={'B-B_unequal':('B','B_unequal'),'B_unequal-A':('B_unequal','A')}
    descriptive_steps={s:{field:float(grand[CELLS.index(x),i]-grand[CELLS.index(y),i]) for i,field in enumerate(FIELDS)} for s,(x,y) in other_steps.items()}
    return {'primary':primary,'secondary_service':secondary,'secondary_mechanism':mechanisms,'descriptive_cell_means':descriptive,'descriptive_D2_contrasts':d2,'descriptive_other_factorial_steps':descriptive_steps,'separate_families_no_studywide_control':True}

def run():
    with (BASE/'execution.lock').open('rb') as lock, (BASE/'worker.lock').open('rb') as worker_lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        fcntl.flock(worker_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=runner.checked(); complete=runner.read(BASE/'completion_receipt.json')
        assert complete['protocol_sha256']==runner.sha(BASE/'protocol.json') and complete['completed_runs']==3852
        files=sorted((BASE/'receipts').glob('*.json'))
        assert len(files)==3852 and {a.name:runner.sha(a) for a in files}==complete['receipt_hashes']
        a=np.full((5,128,3,2,5),np.nan); matched={}; seen=set()
        for f in files:
            number=runner.accept(f,p,matched); assert number not in seen; seen.add(number)
            r=runner.read(f); j=r['job']; x=r['record']
            if j['phase']=='replay': continue
            idx=(CELLS.index(j['cell']),j['index'],runner.SCENARIOS.index(j['scenario']),runner.ALGORITHMS.index(j['algorithm']))
            assert np.isnan(a[idx]).all() and x['requests']==150
            a[idx]=[x[k] for k in FIELDS]
        assert seen==set(range(3852)) and np.isfinite(a).all()
        result=compute(a); result['protocol_sha256']=runner.sha(BASE/'protocol.json'); result['completion_receipt_sha256']=runner.sha(BASE/'completion_receipt.json')
        result['analysis_plan']=p['analysis_plan']
        runner.durable(BASE/'final_analysis_v1.json',result)
        print(json.dumps(result['primary'],indent=2)); print('ANALYSIS COMPLETE:',BASE/'final_analysis_v1.json')

def self_test():
    a=np.zeros((5,128,3,2,5)); a[CELLS.index('A'),:,:,:,0]=2; a[CELLS.index('A_balanced'),:,:,:,0]=1.5; a[CELLS.index('B'),:,:,:,0]=1; a[CELLS.index('B_unequal'),:,:,:,0]=2
    a[CELLS.index('B'),:,:,:,0]+=np.linspace(-.5,.5,128)[:,None,None]
    r=compute(a); assert math.isclose(r['primary']['mean'],-1) and r['primary']['decision']=='replicated_original_direction'
    assert len(r['secondary_service'])==2 and len(r['secondary_mechanism'])==7 and len(r['descriptive_cell_means'])==20
    a[:]=0; assert compute(a)['primary']['decision']=='inconclusive'
    print('PASS: synthetic analysis checks')

if __name__=='__main__':
    parser=argparse.ArgumentParser(); g=parser.add_mutually_exclusive_group(required=True); g.add_argument('--self-test',action='store_true'); g.add_argument('--run',action='store_true'); args=parser.parse_args(); self_test() if args.self_test else run()
