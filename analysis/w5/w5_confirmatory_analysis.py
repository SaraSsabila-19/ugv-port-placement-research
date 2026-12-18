#!/usr/bin/env python3
"""W5.09: bind exogenous workloads and validate the primary analysis.
Preparation only: no dispatch, engine steps, confirmatory runs or approval.
"""
import argparse, collections, copy, hashlib, itertools, json, math, os, shutil, statistics, subprocess, sys, time, zipfile
from pathlib import Path
import w5_main_integration_check as i
import w5a_worker_draft as w
import w5a_controller_validator_draft as v
import w5_parallel_readiness as parallel
need=w.need
INTEGRATION='beaa5577d27d5a65003ffa8c99dbee4f9c11bcc2002d3f629edae5a555af453a'
SUMMARY='9cd39f8d65054bec95b808422c21c3f897583115a1889cb79abccac859fe3608'
PRECISION='40bb4e2232da8214d478ea14bb4c7af2af3bc972b29f474394ec0f45b6997618'
STAGES={'W5B':32,'W5CD':21,'W5E':24}
KEYS=(*i.ARGS,'integration_root','precision')
SCENARIOS=('nominal','academic','hostel')

def seed(stage,n,k):
    return int.from_bytes(hashlib.sha256(f'UGV-W5-CONFIRMATORY-DRAFT-V1|{stage}|{n}|{k}'.encode()).digest()[:8],'big')&((1<<63)-1)

def key(j):
    return tuple(j[k] for k in ('stage','network','seed_index','scenario','algorithm','requests','soc','fleet_id','port_id','policy'))

def matrix(d):
    need(d['status']=='DRAFT_NOT_APPROVED_NOT_EXECUTABLE' and d['confirmatory_execution_authorised'] is False and d['sample_size_provisional'] is True,'Draft status')
    pools={f'{s}|{n}':[seed(s,n,k) for k in range(count)] for s,count in STAGES.items() for n in w.ROLES}
    need(d['seed_pools']==pools and len({x for vals in pools.values() for x in vals})==154,'Seed pool identity')
    expected=set()
    for s,count in STAGES.items():
        factors=(SCENARIOS,('greedy','hungarian'),(150,),(.25,),tuple(w.FLEETS),tuple(w.PORTS),('baseline_time',)) if s=='W5B' else (SCENARIOS[:2],('greedy',),(100,150,200) if s=='W5CD' else (150,),(.25,.5,.75) if s=='W5CD' else (.25,),('F0','Fplus'),('P0','Pplus'),('baseline_time','queue_pressure_draft') if s=='W5E' else ('baseline_time',))
        expected.update((s,*x) for x in itertools.product(w.ROLES,range(count),*factors))
    js=d['jobs'];need(len(js)==len(expected)==7248 and {key(j) for j in js}==expected,'Factorial coverage mismatch')
    need([j['id'] for j in js]==[f'W5MAIN-{k:04d}' for k in range(7248)],'Job identity/order')
    groups=collections.defaultdict(list)
    for j in js:
        s,n,k,sc,algo,req,soc,f,p,policy=key(j)
        need(j['seed']==pools[f'{s}|{n}'][k] and j['roles']==w.ROLES[n] and j['fleet']==w.FLEETS[f] and j['ports']==w.PORTS[p] and j['model']=='E0' and j['execution_authorised'] is False,'Job metadata drift')
        g=f'{s}|{n}|{k}|{sc}|{req}';need(j['workload_group']==g,'Group identity');groups[g].append(j)
    need(len(groups)==540 and collections.Counter(map(len,groups.values()))=={18:192,12:252,8:96},'Workload group cardinality')
    return groups

def analyze(d,rows,*,synthetic=False):
    """Primary endpoint only. Caller must independently authenticate receipts.
    Exact complete registered job list and workload bindings are required.
    """
    from scipy.stats import t
    groups=matrix(d); jobs={j['id']:j for j in d['jobs']}
    vals={};hashes={}
    need(len(rows)==7248,'Incomplete endpoint table')
    for row in rows:
        j=jobs.get(row['id']);need(j is not None and row['id'] not in vals and row['job']==j,'Unknown, duplicate or altered endpoint job')
        need(row['synthetic'] is synthetic and row['archive_validated'] is True,'Endpoint provenance/scope')
        u=row['unserved_requests'];c=row['completed_requests'];need(type(u) is int and type(c) is int and u>=0 and c>=0 and u+c==j['requests'],'Request accounting')
        h=row['canonical_sha256'];need(isinstance(h,str) and len(h)==64 and all(x in '0123456789abcdef' for x in h),'Workload hash')
        need(hashes.setdefault(j['workload_group'],h)==h,'Matched workload drift');vals[row['id']]=100*u/j['requests']
    need(len(hashes)==len(set(hashes.values()))==540,'Workload uniqueness')
    table={key(j):vals[j['id']] for j in jobs.values()}
    def loss(s,n,k,sc,algo,req,soc,f,p,policy):return table[(s,n,k,sc,algo,req,soc,f,p,policy)]
    def J(s,n,k,req,soc,policy):
        def L(f,p):return statistics.mean(loss(s,n,k,sc,'greedy',req,soc,f,p,policy) for sc in SCENARIOS[:2])
        return L('Fplus','P0')-L('Fplus','Pplus')-L('F0','P0')+L('F0','Pplus')
    out={}
    def report(label,n,x,m):
        count=len(x);mean=statistics.mean(x);sd=statistics.stdev(x);se=sd/math.sqrt(count);half=float(t.ppf(1-.05/(2*m),count-1))*se
        out[f'{label}|{n}']={'network':n,'contrast':label,'family_size':m,'n':count,'mean_pp':mean,'sd_pp':sd,'se_pp':se,'ci95_familywise_pp':[mean-half,mean+half] if sd>1e-12 else None,'zero_or_numerically_negligible_variance':sd<=1e-12,'seed_values_pp':x}
    for n in w.ROLES:
        B=[]
        for k in range(32):
            def L(f,p):return statistics.mean(loss('W5B',n,k,sc,algo,150,.25,f,p,'baseline_time') for sc in SCENARIOS for algo in ('greedy','hungarian'))
            B.append(.5*(L('Fplus','Pminus')-L('Fplus','Pplus')+L('Fminus','Pplus')-L('Fminus','Pminus')))
        report('W5B_mismatch',n,B,2)
        S=[];D=[];I=[]
        for k in range(21):
            def jj(req,soc):return J('W5CD',n,k,req,soc,'baseline_time')
            S.append(statistics.mean(jj(req,.75)-jj(req,.25) for req in (100,150,200)))
            D.append(statistics.mean(jj(200,soc)-jj(100,soc) for soc in (.25,.5,.75)))
            I.append((jj(200,.75)-jj(200,.25))-(jj(100,.75)-jj(100,.25)))
        report('W5CD_SOC_moderation',n,S,4);report('W5CD_demand_moderation',n,D,4);report('W5CD_joint_secondary',n,I,2)
        report('W5E_policy_moderation',n,[J('W5E',n,k,150,.25,'queue_pressure_draft')-J('W5E',n,k,150,.25,'baseline_time') for k in range(24)],2)
    return out

def analysis_tests(d):
    rows=[]
    for j in d['jobs']:
        s=j['stage'];f=j['fleet_id'];p=j['port_id'];k=j['seed_index'];u=0
        if s=='W5B' and (f,p) in (('Fplus','Pminus'),('Fminus','Pplus')):u=3+(k%2)
        if s=='W5CD' and (f,p)==('Fplus','P0'):u=int(j['requests']*((j['soc']-.25)*.08+(j['requests']-100)*.0002))
        if s=='W5E' and (f,p)==('Fplus','P0') and j['policy']=='baseline_time':u=3
        rows.append({'id':j['id'],'job':j,'synthetic':True,'archive_validated':True,'unserved_requests':u,'completed_requests':j['requests']-u,'canonical_sha256':w.digest(j['workload_group'].encode())})
    r=analyze(d,rows,synthetic=True)
    for n in w.ROLES:
        need(abs(r[f'W5B_mismatch|{n}']['mean_pp']-7/3)<1e-10,'W5B estimand')
        need(abs(r[f'W5CD_SOC_moderation|{n}']['mean_pp']-4)<1e-10,'SOC estimand')
        need(abs(r[f'W5CD_demand_moderation|{n}']['mean_pp']-2)<1e-10,'Demand estimand')
        need(abs(r[f'W5CD_joint_secondary|{n}']['mean_pp'])<1e-10,'Joint estimand')
        need(abs(r[f'W5E_policy_moderation|{n}']['mean_pp']+2)<1e-10,'Policy estimand')
        need(r[f'W5E_policy_moderation|{n}']['ci95_familywise_pp'] is None,'Zero variance guard')
    tests=[]
    def rejects(label,bad):
        try:analyze(d,bad,synthetic=True)
        except RuntimeError:tests.append(label)
        else:raise RuntimeError('Negative control accepted '+label)
    rejects('missing_job',rows[:-1]);rejects('duplicate_job',[rows[1],*rows[1:]])
    for label,field,value in [('scope','synthetic',False),('unvalidated','archive_validated',False),('bad_count','unserved_requests',-1),('workload_drift','canonical_sha256','a'*64),('unknown_id','id','pilot')]:
        bad=list(rows);bad[0]={**bad[0],field:value};rejects(label,bad)
    bad=list(rows);bad[0]={**bad[0],'job':{**bad[0]['job'],'seed':0}};rejects('seed_drift',bad)
    return {'synthetic_estimands_checked':10,'negative_controls':tests,'zero_variance_guard':True,'observed_confirmatory_outcomes_used':False}

def verify(a):
    need(w.sha(Path(i.__file__))==INTEGRATION,'Integration implementation drift');need(w.sha(a.precision)==PRECISION,'Precision evidence drift')
    need(w.sha(a.integration_root/'integration_summary.json')==SUMMARY,'Integration summary drift')
    c,history=i.verify(a);d=w.read(a.design);groups=matrix(d)
    r=w.read(a.integration_root/'integration_summary.json');need(r['status']=='W5_MAIN_INTEGRATION_TECHNICAL_PASS_CONFIRMATORY_BLOCKED' and r['technical_jobs_completed']==16 and r['confirmatory_jobs_executed']==0 and r['confirmatory_execution_authorised'] is False,'Integration scope')
    return c,history,d,groups,r

def workload_child(a,c,groups,n,sc):
    root=a.output/'workload_preparation'/f'{n}-{sc}';root.mkdir()
    template=next(j for j in i.jobs() if j['network']==n and j['scenario']==sc)
    pf,sim,raw,backend,work,homes,ports=i.prepare(a,c,template,root/'runtime')
    target=a.output/'canonical_workloads';records=[]
    for g,js in sorted(groups.items()):
        j=js[0]
        if (j['network'],j['scenario'])!=(n,sc):continue
        def generate():
            od,rr=sim.prepare_canonical_trial(j['requests'],demand_seed=sim.derive_trial_seed(j['seed'],'demand'),arrival_seed=sim.derive_trial_seed(j['seed'],'arrival'))
            need(len(od)==len(rr)==len(set(od))==j['requests'],'Canonical count '+g)
            need([r.request_id for r in rr]==list(range(1,j['requests']+1)) and all((r.pickup_node,r.dropoff_node)==pair and r.pickup_node!=r.dropoff_node and 0<=r.arrival_time_s<=1800 and r.max_wait_s==480 and sim.nx.has_path(sim.G,*pair) for r,pair in zip(rr,od)),'Canonical row '+g)
            need(all(x.arrival_time_s<=y.arrival_time_s for x,y in zip(rr,rr[1:])),'Arrival order '+g)
            return w.encode_trial(sim,rr)
        data=generate();need(data==generate(),'Nonreproducible workload '+g);digest=w.digest(data)
        name=g.replace('|','_')+'.csv';path=target/name
        with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        records.append({'workload_group':g,'canonical_file':'canonical_workloads/'+name,'canonical_sha256':digest,'requests':j['requests'],'seed':j['seed'],'network':n,'scenario':sc,'job_count':len(js)})
    need(backend.verify_guards(sim,raw)==7 and not (work/'results').exists(),'Preparation execution guard')
    pf.source_check(a.candidate,a.w2,a.um);pf.candidate_files(a.candidate)
    v.durable(root/'workloads.json',records);print(n,sc,'WORKLOADS',len(records),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in (*KEYS,'output'):p.add_argument('--'+k.replace('_','-'),type=Path,required=True)
    p.add_argument('--preparation-only',action='store_true');p.add_argument('--child',nargs=2);a=p.parse_args();need(a.preparation_only,'Preparation-only gate')
    for k in (*KEYS,'output'):setattr(a,k,getattr(a,k).resolve())
    c,history,d,groups,r=verify(a)
    if a.child:
        need(os.environ.get('W5_PREFLIGHT_PARENT')==str(os.getppid()),'Child controller binding');n,sc=a.child;need(n in w.ROLES and sc in SCENARIOS,'Child scope');workload_child(a,c,groups,n,sc);return
    need(len(os.sched_getaffinity(0))>=6,'Six available CPUs required')
    need(not a.output.exists() and a.output.parent.is_dir() and not any(a.output.is_relative_to(x) for x in (a.kit,a.candidate,a.w2,a.um,a.integration_root)),'Fresh isolated output')
    need(shutil.disk_usage(a.output.parent).free>=c['disk_reserve_bytes']+i.b.BUFFER+1024**3,'Disk gate')
    a.output.mkdir();(a.output/'workload_preparation').mkdir();(a.output/'canonical_workloads').mkdir()
    # Independently revalidate the existing 16 archives; never execute them again.
    audits=[]
    for j in i.jobs():
        folder=a.integration_root/j['id'];need((folder/'runtime/historical_source_expectation.json').is_file(),'Missing historical expectation')
        x=i.audit(folder,j,history);record=next(y for y in r['results'] if y['job']==j)
        need(w.sha(folder/'runtime/technical_report.json')==record['report_sha256'] and x['validation']['core']['canonical_sha256']==record['canonical_sha256'] and x['selector_counts']==record['selector_counts'],'Integration report mismatch')
        audits.append(record['report_sha256'])
    print('INTEGRATION ARCHIVES REVALIDATED:',len(audits),flush=True)
    tests=analysis_tests(d);print('ANALYSIS SYNTHETIC TESTS:',tests,flush=True)
    commands=[]
    for n in w.ROLES:
        for sc in SCENARIOS:
            cmd=[sys.executable,'-B',str(Path(__file__).resolve()),'--preparation-only','--child',n,sc]
            for k in (*KEYS,'output'):cmd.extend(['--'+k.replace('_','-'),str(getattr(a,k))])
            commands.append((n,sc,cmd))
    # Isolated interpreter per network/scenario, no shared simulator globals.
    for n,sc,cmd in commands:
        log=a.output/f'prepare_{n}_{sc}.log'
        with log.open('xb') as f:
            p=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,env={**os.environ,**parallel.ENV,'W5_PREFLIGHT_PARENT':str(os.getpid())},timeout=1800)
        print(log.read_text(errors='replace')[-2000:],flush=True);need(p.returncode==0,'Workload preparation failed '+str(log))
    bindings={}
    for n,sc,_ in commands:
        for row in w.read(a.output/'workload_preparation'/f'{n}-{sc}'/'workloads.json'):
            g=row['workload_group'];need(g in groups and g not in bindings,'Duplicate/unknown workload');need(w.sha(a.output/row['canonical_file'])==row['canonical_sha256'],'Workload file drift');bindings[g]=row
    need(set(bindings)==set(groups) and len({x['canonical_sha256'] for x in bindings.values()})==540,'Workload coverage/uniqueness')
    previous={x['canonical_sha256'] for x in c['job_bindings']}|{x['canonical_sha256'] for x in r['results']}
    need(not previous&{x['canonical_sha256'] for x in bindings.values()},'Prior workload overlap')
    jobs=[{'job':j,**{k:bindings[j['workload_group']][k] for k in ('canonical_file','canonical_sha256')}} for j in d['jobs']]
    v.durable(a.output/'W5_MAIN_WORKLOAD_BINDINGS_DRAFT.json',{'status':'DRAFT_EXECUTION_BLOCKED','job_count':7248,'workload_count':540,'design_sha256':i.DESIGN,'protocol_sha256':i.PROTOCOL,'preflight_sha256':w.sha(Path(__file__)),'job_bindings':jobs,'confirmatory_execution_authorised':False})
    summary={'status':'W5_09_PREFLIGHT_PASS_CONFIRMATORY_BLOCKED','integration_archives_revalidated':len(audits),'jobs_bound':len(jobs),'workloads_bound':len(bindings),'independent_seeds':154,'analysis_tests':tests,'cpu_affinity_count':len(os.sched_getaffinity(0)),'binding_sha256':w.sha(a.output/'W5_MAIN_WORKLOAD_BINDINGS_DRAFT.json'),'confirmatory_engine_runs':0,'confirmatory_execution_authorised':False}
    v.durable(a.output/'preflight_summary.json',summary)
    # Compact review evidence includes bindings and workload hashes, not runtime copies.
    names=['W5_MAIN_WORKLOAD_BINDINGS_DRAFT.json','preflight_summary.json']+[x['canonical_file'] for x in bindings.values()]
    dest=a.output/'W5_09_PREFLIGHT_EVIDENCE.zip'
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in sorted(names):z.write(a.output/name,name)
    with zipfile.ZipFile(dest) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(names)) and set(z.namelist())==set(names),'Evidence zip integrity')
        for name in names:need(w.digest(z.read(name))==w.sha(a.output/name),'Evidence zip hash mismatch')
    print(json.dumps(summary,indent=2));print('EVIDENCE:',dest,'SHA256:',w.sha(dest),flush=True)
if __name__=='__main__':main()
