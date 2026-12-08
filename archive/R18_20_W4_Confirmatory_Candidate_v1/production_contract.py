"""Draft W4 contract. No experiment can be enabled by this review package."""
import hashlib,json,itertools,math,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE/'technical/R18_9_isolated_integration_v1/baseline'
SCENARIOS=('nominal','academic','hostel')
CELLS=('A','A_balanced','A_proportional','A_balanced_unequal_fleet')
ALGORITHMS=('greedy','hungarian')
SIZES={'technical':2,'pilot':4,'confirmatory':128}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def read(p):return json.loads(Path(p).read_bytes())
def write(p,x):
    with Path(p).open('xb') as f:f.write(canon(x)+b'\n')
def flatten(x):
    if type(x) is int:yield x
    elif isinstance(x,dict):
        for v in x.values():yield from flatten(v)
    elif isinstance(x,list):
        for v in x:yield from flatten(v)
    else:raise RuntimeError('Unexpected historical seed data')
def seed(phase,i):
    need(phase in SIZES and type(i) is int and 0<=i<SIZES[phase],'Invalid seed identity')
    return int.from_bytes(hashlib.sha256(f'UGV-STUDY2-W4-UM-V1|{phase.upper()}|{i}'.encode()).digest()[:8],'big')&((1<<63)-1)
def pool(phase):return [seed(phase,i) for i in range(SIZES[phase])]
def profile(j):return read(BASE/'profiles'/f"{j['scenario']}__{j['cell']}.json")
def jobs(phase):
    out=[]
    for i,s,c,a in itertools.product(range(SIZES[phase]),SCENARIOS,CELLS,ALGORITHMS):
        j={'id':f'{len(out):04d}','phase':phase,'network_id':'UM','scenario':s,'cell':c,'algorithm':a,'seed_index':i,'seed':seed(phase,i),'requests':150,'initial_soc':.25,'model':'E0','simulation_authorised':False,'validation_only':phase=='technical'}
        j['profile_sha256']=hashlib.sha256(canon(profile(j))).hexdigest();out.append(j)
    return out
def check_job(j):
    need(type(j) is dict and j.get('phase') in SIZES,'Invalid job phase')
    n=j.get('id');need(isinstance(n,str) and re.fullmatch(r'\d{4}',n) is not None,'Invalid job identity')
    plan=jobs(j['phase']);i=int(n);need(i<len(plan) and j==plan[i],'Foreign job or plan drift')
def execution_gate(*args,**kwargs):
    raise RuntimeError('W4 execution is not authorised; this package permits workload preflight only')
def audit_replay():
    r=read(HERE/'replay_report.json');plan=read(HERE/'REPLAY_PLAN.json');approval=read(HERE/'R18_17_Historical_Replay_APPROVAL.json')
    need(sha(HERE/'replay_report.json')=='976c6f966c13faf5fe263929a8242b3bdf3a57639263d9f2b9025b3885307b96','Replay report changed')
    need(r['status']=='HISTORICAL_REPLAY_PARITY_PASS_W4_BLOCKED' and r['historical_replays_executed']==24 and r['new_w4_experiments_executed']==0 and r['w4_execution_authorised'] is False,'Replay status/scope')
    need(sha(HERE/'REPLAY_PLAN.json')==r['plan_sha256']==approval['plan_sha256'] and approval['job_numbers']==list(range(12,36)) and approval['w4_execution_authorised'] is False and approval['historical_replay_authorised'] is True,'Replay plan/approval mismatch')
    need(len(r['jobs'])==24 and [j['reference_job_number'] for j in r['jobs']]==list(range(12,36)),'Replay block incomplete')
    counts={};cells=0
    schema={'assignment_events.csv':22,'charging_events.csv':20,'leg_execution_events.csv':13,'passenger_events.csv':10,'request_results.csv':22,'run_summary.csv':84,'vehicle_results.csv':31}
    for j,ref in zip(r['jobs'],plan['jobs']):
        path=HERE/'preflight/historical/receipts'/f"{j['reference_job_number']:04d}.json"; rec=read(path)
        need(j['reference_job_number']==ref['reference_job_number'] and j['reference_receipt_sha256']==ref['reference_receipt_sha256']==sha(path),'Reference fingerprint mismatch')
        need(j['canonical_sha256']==ref['canonical_sha256']==rec['record']['canonical_sha256'],'Demand mismatch')
        need(j['status']=='PASS' and j['validation_only'] is True and j['w4_experiment'] is False and j['receipt_fields_compared']==36,'Parity scope')
        need({k:v['fields_compared'] for k,v in j['csv_checks'].items()}==schema,'CSV parity schema')
        for k,v in j['csv_checks'].items():counts[k]=counts.get(k,0)+v['rows'];cells+=v['rows']*v['fields_compared']
    need(sum(counts.values())==20090 and cells==313597,'Parity counts mismatch')
    return {'replay_report_sha256':sha(HERE/'replay_report.json'),'references':24,'reported_csv_rows':counts,'reported_csv_fields':cells,'reported_receipt_fields':864,'raw_replays_rechecked_here':False}
def draft():
    old=read(HERE/'historical_seed_registry.json');prior=set()
    for p in old.values():prior.update(flatten(p['trial_seeds']));prior.update(flatten(p['replay_seeds']))
    new=[s for phase in SIZES for s in pool(phase)];need(len(new)==len(set(new)) and not set(new)&prior,'Seed collision; stop, do not redraw')
    return {'status':'DRAFT_REVIEW_ONLY','network':'UM','baseline_sha256':sha(BASE/'BASELINE.json'),'approval_required':True,'simulation_authorised':False,'pilot_authorised':False,'confirmatory_authorised':False,'historical_replay_audit':audit_replay(),'historical_seed_registry_sha256':sha(HERE/'historical_seed_registry.json'),'historical_seeds_checked':len(prior),'seed_namespace':'UGV-STUDY2-W4-UM-V1','seed_pools':{p:pool(p) for p in SIZES},'job_counts':{p:len(jobs(p)) for p in SIZES},'jobs_sha256':{p:hashlib.sha256(canon(jobs(p))).hexdigest() for p in SIZES},'operating_point':read(BASE/'BASELINE.json')['operating_point'],'primary_endpoint':'unserved requests per 100','primary_contrast':'(A_balanced_unequal_fleet - A_proportional) - (A_balanced - A)','unit':'one independent matched seed block; equal average over 3 scenarios and 2 dispatch algorithms in each cell','inference':'two-sided paired-t 95% CI on confirmatory seed contrasts; positive if lower > 0, negative if upper < 0, otherwise inconclusive','secondary_service_rule':'two simple effects of balancing (equal-fleet A_balanced minus A, unequal-fleet A_balanced_unequal_fleet minus A_proportional), Bonferroni-adjusted two-sided 97.5% paired-t intervals; claim crossover only when equal-fleet interval is entirely negative and unequal-fleet interval entirely positive; interaction alone does not establish crossover', 'pilot_rule':'technical feasibility and capacity only; separate pilot seeds, no inclusion in confirmatory inference, no outcome-dependent redesign or seed count','confirmatory_rule':'128 seeds proposed to match W2; freeze after feasibility and capacity review; all 3072 jobs required; no adaptive stopping','network_comparison':'UM-specific interaction first; comparison with independent UTP W2 is secondary, not proof of generality or causal network effects','failure_rule':'stop on invalid or incomplete job; preserve failed workspace; no outcome-dependent retry or exclusion','provenance':'guarded application snapshot plus actual effective adapter, worker, validator and original source fingerprints required','implementation_sha256':{n:sha(HERE/n) for n in ('production_contract.py','production_worker.py','check_preflight.py','test_contract.py')}}
def check_draft():
    p=read(HERE/'W4_PROTOCOL_DRAFT.json');need(p==draft(),'Draft protocol drift');return p
