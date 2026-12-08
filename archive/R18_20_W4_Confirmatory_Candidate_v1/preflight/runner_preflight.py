"""Review-only controller contract and historical replay reference audit.
No worker launch, simulator import, campaign writes, or seed generation.
"""
import argparse, copy, hashlib, importlib.metadata as md, itertools, json, math, platform, re, shutil, sys
from pathlib import Path
from collections import Counter
from audit_completed import sha, canonical, need, S, C, A
HERE=Path(__file__).resolve().parent
W2_SHA='df591ebef07718f3b28ebe98dbea5b08d8dc6fd225dea18ca7e6d1582c8eb507'
FREEZE_SHA='01c6f428bf006f18b6d2658abb7c4cea94439540423d2360396f1508ac39be4d'

def read(p):return json.loads(Path(p).read_bytes())
def digest(p):return sha(Path(p).read_bytes())
def check_file(root,rel,h):
    root=Path(root).resolve(strict=True); p=root/rel
    need(p.resolve(strict=True).is_relative_to(root) and p.is_file() and not p.is_symlink(),f'Unsafe source {p}')
    need(digest(p)==h,f'Changed source {p}')
    return p

def references():
    p=read(HERE/'historical/protocol.json'); c=read(HERE/'historical/completion_receipt.json')
    need(digest(HERE/'historical/protocol.json')==W2_SHA==c['protocol_sha256'] and c['completed_runs']==len(c['receipt_hashes'])==3084,'Historical campaign completion identity')
    jobs=[]; paired={}
    for i in range(12,36):
        name=f'{i:04d}.json'; path=HERE/'historical/receipts'/name; r=read(path); j=r['job']; rec=r['record']
        need(digest(path)==c['receipt_hashes'][name] and r['protocol_sha256']==W2_SHA and r['job_number']==i and j==p['jobs'][i],'Historical receipt identity')
        need(j['phase']=='extension' and j['index']==0 and rec['trial_seed']==p['trial_seeds'][0] and rec['requests']==150 and rec['initial_soc']==.25,'Unexpected reference job')
        need(rec['completed_requests']+rec['unserved_requests']==150,'Request total')
        s=j['scenario']; h=rec['canonical_sha256']; need(paired.setdefault(s,h)==h,'Unmatched historical demand')
        jobs.append({'reference_job_number':i,'scenario':s,'cell':j['cell'],'algorithm':j['algorithm'],'seed':rec['trial_seed'],'reference_receipt_sha256':digest(path),'canonical_sha256':h,'archive_file_count':len(r['archive_checksums'])})
    need({(r['scenario'],r['cell'],r['algorithm']) for r in jobs}==set(itertools.product(S,C,A)),'Historical block incomplete')
    return p,c,jobs

def plan():
    jobs=[]
    for block,s,c,a in itertools.product(('DRY-0','DRY-1'),S,C,A):
        p=read(HERE/'baseline/profiles'/f'{s}__{c}.json')
        need(p['runtime_enabled'] is False and p['simulation_authorised'] is False,'Profile enabled')
        jobs.append({'job_number':len(jobs),'network_id':'UM','block_label':block,'scenario':s,'cell':c,'algorithm':a,'profile_sha256':sha(canonical(p)),'validation_only':True})
    return {'kind':'DRY_RUN_CONTROLLER_CONTRACT','jobs':jobs,'simulation_authorised':False,'runtime_enabled':False,'confirmatory_seed_count':None,'confirmatory_seed_namespace':None}

def check_state(p,receipts,archives,logs):
    """Pure contract test, not a scientific receipt validator. All records are mock."""
    need(p['kind']=='DRY_RUN_CONTROLLER_CONTRACT' and p['simulation_authorised'] is False and p['runtime_enabled'] is False,'Invalid dry-run plan')
    n=len(receipts); need(n<=len(p['jobs']),'Too many mock receipts'); matched={}; used=set()
    for k,r in enumerate(receipts):
        need(r['job']==p['jobs'][k] and r['plan_sha256']==sha(canonical(p)) and r['kind']=='MOCK_CONTROLLER_RECEIPT' and r['validation_only'] is True and r['experimental_completion'] is False,'Wrong receipt identity or prefix')
        job=r['job']; key=(job['block_label'],job['scenario']); h=r['mock_workload_sha256']; need(matched.setdefault(key,h)==h,'Unmatched workload')
        expected=f'MOCK-{k:04d}'; need(r['archive_id']==expected and expected not in used,'Wrong or duplicate archive'); used.add(expected)
    need(len(set(archives))==len(archives) and set(archives)==used,'Orphan, missing or duplicate archive')
    need(len(set(logs))==len(logs) and set(logs)==set(range(n)),'Orphan, missing or duplicate attempt log')
    return n

def require_real_execution(*args,**kwargs):
    raise RuntimeError('Production worker not implemented or authorised in this review package')

def self_test(p):
    receipts=[{'kind':'MOCK_CONTROLLER_RECEIPT','validation_only':True,'experimental_completion':False,'job':j,'plan_sha256':sha(canonical(p)),'archive_id':f'MOCK-{i:04d}','mock_workload_sha256':sha(canonical([j['block_label'],j['scenario']]))} for i,j in enumerate(p['jobs'])]
    n=len(receipts); arcs=[r['archive_id'] for r in receipts]; logs=list(range(n)); tests=[]
    for k in range(n+1):need(check_state(p,receipts[:k],arcs[:k],logs[:k])==k,'Valid prefix rejected')
    def reject(name,fn):
        try:fn()
        except (ValueError,RuntimeError):tests.append(name)
        else:raise RuntimeError('Negative control accepted: '+name)
    def change(name,idx,key,value):
        r=copy.deepcopy(receipts);r[idx][key]=value;reject(name,lambda:check_state(p,r,arcs,logs))
    change('duplicate job',1,'job',receipts[0]['job']); change('foreign protocol',0,'plan_sha256','0'*64); change('wrong network',0,'job',{**receipts[0]['job'],'network_id':'UTP'}); change('wrong profile',0,'job',{**receipts[0]['job'],'profile_sha256':'0'*64});change('wrong algorithm',0,'job',{**receipts[0]['job'],'algorithm':'invalid'});change('unmatched workload',1,'mock_workload_sha256','0'*64);change('duplicate archive identity',1,'archive_id',arcs[0]);change('false experimental completion',0,'experimental_completion',True);change('technical archive masquerading as mock',0,'kind','R18.13B_COMPLETED_TECHNICAL_FIXTURE');change('not validation-only',0,'validation_only',False)
    reject('gap in prefix',lambda:check_state(p,receipts[1:],arcs[1:],logs[1:]));reject('orphan archive',lambda:check_state(p,receipts,arcs+['ORPHAN'],logs));reject('missing archive',lambda:check_state(p,receipts,arcs[:-1],logs));reject('duplicate archive',lambda:check_state(p,receipts,arcs+[arcs[0]],logs));reject('orphan attempt',lambda:check_state(p,receipts,arcs,logs+[n]));reject('missing attempt',lambda:check_state(p,receipts,arcs,logs[:-1]));reject('production launch',require_real_execution)
    return {'mock_jobs':n,'valid_prefixes':n+1,'negative_controls':tests,'actual_workers_launched':0}

def live(source,w2,p,c,jobs):
    need(sys.flags.optimize==0 and sys.dont_write_bytecode,'Use python -B without optimisation')
    need(digest(w2/'protocol.json')==W2_SHA and read(w2/'completion_receipt.json')==c,'Live historical protocol/completion mismatch')
    for rel,h in p['fingerprints'].items():check_file(w2,rel,h)
    b=read(HERE/'baseline/BASELINE.json')
    for spec in b['original_source'].values():check_file(source,spec['path'],spec['sha256'])
    for s in S:
        pr=read(HERE/'baseline/profiles'/f'{s}__A.json');check_file(HERE/'baseline',pr['hotspots']['path'],pr['hotspots']['sha256'])
    need(platform.python_version()=='3.14.4' and sys.executable==p['environment']['executable'],'Python version/path mismatch')
    req=HERE/'historical/requirements-freeze.txt';need(digest(req)==FREEZE_SHA,'Requirements reference mismatch')
    def norm(x):return re.sub(r'[-_.]+','-',x).lower()
    expected={norm(k):v for k,v in (line.split('==',1) for line in req.read_text().splitlines() if line)}; actual={norm(d.metadata['Name']):d.version for d in md.distributions()};need(actual==expected and len(actual)==43,'Package parity failure')
    need(shutil.disk_usage(w2).free>=5*1024**3+64*1024**2,'Storage gate failed')
    # Load the fingerprinted historical runner for its READ-ONLY accept function only.
    # No calls to worker, batch, prepare or simulator imports.
    sys.path.insert(0,str(w2));import runner
    need(Path(runner.__file__).resolve()==(w2/'runner.py').resolve(),'Wrong runner module')
    need(runner.checked(full=False)==p,'Original W2 check failure')
    matched={}; results=[]
    for j in jobs:
        i=j['reference_job_number']; path=w2/'receipts'/f'{i:04d}.json';need(digest(path)==j['reference_receipt_sha256'],'Live receipt mismatch')
        need(runner.accept(path,p,matched)==i,'Historical read-only acceptance failed')
        results.append(i);print('PASS historical reference archive:',i,flush=True)
    return {'source_fingerprints_verified':len(p['fingerprints']),'um_original_sources_verified':len(b['original_source']),'packages_verified':len(actual),'historical_reference_archives_verified':results,'historical_archive_file_hashes':sum(j['archive_file_count'] for j in jobs),'available_GiB':shutil.disk_usage(w2).free/1024**3}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--source-root',type=Path);ap.add_argument('--w2-root',type=Path);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--offline-only',action='store_true');x=ap.parse_args()
    p,c,jobs=references();dry=plan();tests=self_test(dry)
    report={'status':'OFFLINE_CONTROLLER_CONTRACT_PASS_LIVE_REFERENCE_AUDIT_PENDING','historical_reference_jobs':jobs,'controller_contract':tests,'dry_plan_sha256':sha(canonical(dry)),'historical_replay_authorised':False,'simulation_authorised':False,'experimental_simulations_executed':0,'legacy_replays_executed':0,'production_runner_validated':False}
    if not x.offline_only:
        need(x.source_root is not None and x.w2_root is not None,'Live source roots required');s=x.source_root.resolve();w=x.w2_root.resolve();out=x.output.resolve();need(not any(out.is_relative_to(p) for p in (s,w,HERE)),'Output path inside protected source');report['live']=live(s,w,p,c,jobs);report['status']='RUNNER_CONTRACT_AND_REPLAY_REFERENCES_PASS_EXECUTION_BLOCKED'
    with x.output.open('x') as f:json.dump(report,f,indent=2,allow_nan=False);f.write('\n')
    print(report['status']);print('Mock jobs:',tests['mock_jobs'],'| Negative controls:',len(tests['negative_controls']),'| Experimental simulations: 0');print('Output:',x.output)
