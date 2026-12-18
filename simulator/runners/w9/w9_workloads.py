"""Offline canonical workload binding for the entire W9 design.
No engine trial, live reset, execution restoration, or engine step.
"""
import itertools,hashlib,json,subprocess,sys,os,tempfile
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from w9_guarded_preparation import initialise,ensure_canonical,prepare_payload,check_guards,check_manifest,need,sha,read
from w9_design import calibration,charger,job,NETS,SCENARIOS,MODELS,audit_rows,technical,validate_tq_coverage
from w9_worker import compile_restoration,original_reference_paths,replay_job,replay_context
from w9_replay_compare import load_authenticated_archive,compare_results,result_members

PREP='4716f2b6a65e0c0b63de281650cb35f1a7cdbbb447df7b911ee727b3ec5092d4'
def write(p,o):
    with p.open('x') as f:json.dump(o,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
def group_plan(root):
    tq=read(root/'outputs/TQ_DRAFT.json');cal=calibration();cc=charger()
    need(tq==technical(read(root/'evidence/UTP_replay_references.json'),read(root/'outputs/UM_REPLAY_REFERENCES.json')) and validate_tq_coverage(tq) and len(cal)==384 and len(cc)==3072,'Registry counts/coverage')
    need(cal==read(root/'outputs/CAL_DRAFT.json') and cc==read(root/'outputs/CONF_C_DRAFT.json'),'Packaged registry drift')
    # A has not been allocated SOC points; these are workload identities ONLY.
    # A's model duplication is for paired-demand verification, not extra runs.
    aa=[job('CONF-A',n,i,sc,'Fplus','aligned',6,600,m,'TEST') for n,m,i,sc in itertools.product(NETS,MODELS,range(16),SCENARIOS)]
    for r in aa:r['job_id']='WORKLOAD-ONLY|'+r['workload_group']+'|'+r['model']
    rows=[r for r in tq if r['category']=='TQ_COVERAGE']+cal+cc+aa
    audit_rows(rows);g={};variants={}
    for r in rows:
        k=r['workload_group'];ident={f:r[f] for f in ('network','seed','scenario','requests','stage','seed_index')}
        need(g.setdefault(k,ident)==ident,'Unmatched group');variants.setdefault(k,set()).add(r['model'])
    need(Counter(x['stage'] for x in g.values())=={'TQ':80,'CAL':48,'CONF-A':96,'CONF-C':192},'Group count')
    return {k:{**v,'models':sorted(variants[k])} for k,v in sorted(g.items())}

def check_prep(root):
    p=root/'evidence/W9_GUARDED_PREPARATION_REPORT.json';need(sha(p)==PREP,'Prior local preparation fingerprint');d=read(p)
    need(d['status']=='GUARDED_PREPARATION_PASS_EXECUTION_BLOCKED' and d['simulations_executed']==d['engine_steps_executed']==0 and d['execution_authorised'] is False,'Prior guard scope');r=[x for g in d['reports'] for x in g['records']];need(len(r)==len({x['job_id'] for x in r})==104,'Preparation identity count')
    need(all(x['run_state_unchanged'] for x in r),'Live preparation changed state');return {x['job_id']:x for x in r}

def child(root,out,n,sc,m):
    plan=group_plan(root);case=out/'startup';sim,raw,work,candidate=initialise(root,case,n,sc,m);compile_restoration(raw,(work/'app.py').read_bytes());d={};fresh=[];tq={j['workload_group']:j for j in read(root/'outputs/TQ_DRAFT.json') if j['category']=='TQ_COVERAGE'}
    for k,x in plan.items():
        if (x['network'],x['scenario'])!=(n,sc) or m not in x['models']:continue
        j={**x,'model':m};b,h=ensure_canonical(sim,j);fname=hashlib.sha256(k.encode()).hexdigest()+'.csv';(out/fname).write_bytes(b);d[k]={**x,'file':fname,'canonical_sha256':h,'model_checked':m}
        if k in tq:fresh.append(prepare_payload(sim,raw,tq[k],b))
    need(sim._SHARED_RIDE_ENGINE is None and not (work/'results').exists() and not any(sim.RUN.get(k,False) for k in ('headless_running','batch_running','experiment_started')),'Unexpected execution state');check_guards((work/'app.py').read_bytes());check_manifest(candidate)
    write(out/'TQ_PREPARATION.json',fresh);write(out/'GROUP.json',d);print(n,sc,m,'WORKLOAD GROUPS PASS',len(d),flush=True)

def bind(rows,manifest):
    out=[]
    for r in rows:
        if r['category']=='TQ_REPLAY':out.append(r);continue
        k=r['workload_group'];x=manifest[k];need(all(r[f]==x[f] for f in ('network','seed','scenario','requests','stage','seed_index')),'Registry/group mismatch');out.append({**r,'canonical_sha256':x['canonical_sha256'],'canonical_workload':x['file']})
    return out

def parent(root,out):
    need(sys.dont_write_bytecode and sys.flags.optimize==0,'Use -B without -O');check_manifest(root);prep=check_prep(root);plan=group_plan(root);out.mkdir();(out/'workloads').mkdir();(out/'groups').mkdir();manifest={};nmodel=0;fresh_preparations=[]
    for n,sc,m in itertools.product(NETS,SCENARIOS,MODELS):
        if not any((v['network'],v['scenario'])==(n,sc) and m in v['models'] for v in plan.values()):continue
        case=out/'groups'/(n+'_'+sc+'_'+m);case.mkdir();subprocess.run([sys.executable,'-I','-B','-u',str(Path(__file__).resolve()),'child',str(root),str(case),n,sc,m],check=True)
        fresh_preparations+=read(case/'TQ_PREPARATION.json')
        for k,v in read(case/'GROUP.json').items():
            b=(case/v['file']).read_bytes();need(hashlib.sha256(b).hexdigest()==v['canonical_sha256'],'Group bytes drift');dest=out/'workloads'/v['file']
            if k in manifest:need(dest.read_bytes()==b and manifest[k]['canonical_sha256']==v['canonical_sha256'],'Model changes matched demand')
            else:dest.write_bytes(b);manifest[k]={**plan[k],'file':dest.relative_to(out).as_posix(),'canonical_sha256':v['canonical_sha256'],'verified_models':[]}
            manifest[k]['verified_models'].append(m);nmodel+=1
    need(nmodel==560 and set(manifest)==set(plan) and all(sorted(v['verified_models'])==v['models'] for v in manifest.values()),'Incomplete workload coverage');need(len({x['canonical_sha256'] for x in manifest.values()})==len(manifest),'Fresh group workload collision')
    prior=read(root/'evidence/PRIOR_FRESH_WORKLOAD_MANIFEST.json');stable={k for k,v in plan.items() if v['stage']!='TQ'};need(len(stable)==336 and all(manifest[k]['canonical_sha256']==prior[k]['canonical_sha256'] for k in stable),'Unchanged scientific workload drift')
    tq=read(root/'outputs/TQ_DRAFT.json');replay={};historical_checks=[]
    fp={x['job_id']:x for x in fresh_preparations};need(len(fp)==len(fresh_preparations)==80,'Fresh TQ preparation coverage');write(out/'REBALANCED_TQ_PREPARATION.json',fresh_preparations)
    for r in tq:
        if r['category']=='TQ_COVERAGE':
            need(fp[r['job_id']]['canonical_sha256']==manifest[r['workload_group']]['canonical_sha256'] and fp[r['job_id']]['run_state_unchanged'],'Rebalanced TQ preparation drift')
        else:
            j=replay_job(r);ref=r['reference'];k=j['network']+'|'+j['job_id']
            if k not in replay:
                ap,rp=original_reference_paths(root,ref);rec,files=load_authenticated_archive(ap,rp,ref['receipt_sha256'],ref['archive_sha256']);prefix=f"runtime/{j['scenario']}/results/{j['job_id']}/";b=files[prefix+'canonical_requests.csv'];need(hashlib.sha256(b).hexdigest()==j['canonical_sha256']==prep[j['job_id']]['canonical_sha256'],'Historical workload drift');p=out/'workloads'/('replay_'+j['job_id']+'.csv');p.write_bytes(b);replay[k]={'file':p.relative_to(out).as_posix(),'canonical_sha256':j['canonical_sha256'],'archive_sha256':ref['archive_sha256'],'receipt_sha256':ref['receipt_sha256']}
                # Offline revalidation of authentic completed outputs; no replay execution.
                from w9_terminal import validate
                from t1d_direction_audit import DirectionAuditor
                settings=read(root/'historical_settings'/j['network']/(j['job_id']+'.json'));ctx=replay_context(settings,j);parity=compare_results(files,files,ctx,ctx,read(root/'evidence/T1D_replay_volatile_allowlist.json'))
                with tempfile.TemporaryDirectory(prefix='historic_check_',dir=out) as td:
                    d=Path(td);folder=d/'runtime'/j['scenario']/'results'/j['job_id'];folder.mkdir(parents=True)
                    for name,data in result_members(files,ctx).items():(folder/name).write_bytes(data)
                    validated=validate(root,d,folder,j,{'settings':settings,'fleet':settings['initial_fleet'],'canonical':b},ctx['engine_sha256']);need(validated['core']==rec['core'],'Historical core validator drift')
                    gname='utp_graph.graphml' if j['network']=='UTP' else 'UM_road_graph.graphml';gp=d/gname;gp.write_bytes(files[f"runtime/{j['scenario']}/{gname}"]);aud=DirectionAuditor.from_graphml(gp,settings['input_files']['road_graph']['sha256']);direction,_=aud.audit_leg_csv((folder/'leg_execution_events.csv').read_bytes(),j['job_id'],'directed')
                historical_checks.append({'network':j['network'],'job_id':j['job_id'],'core':validated['core'],'historical':validated['historical'],'self_comparator':parity,'direction_audit':direction})
    need(len(historical_checks)==len(replay)==24 and not {v['canonical_sha256'] for v in manifest.values()}&{v['canonical_sha256'] for v in replay.values()},'Replay/workload collision')
    bound=bind(tq,manifest)
    for r in bound:
        if r['category']=='TQ_REPLAY':j=replay_job(r);x=replay[j['network']+'|'+j['job_id']];r.update(canonical_sha256=x['canonical_sha256'],canonical_workload=x['file'])
    for name,o in [('HISTORICAL_REVALIDATION.json',historical_checks),('WORKLOAD_MANIFEST.json',manifest),('REPLAY_WORKLOADS.json',replay),('TQ_BOUND.json',bound),('CAL_BOUND.json',bind(calibration(),manifest)),('CONF_C_BOUND.json',bind(charger(),manifest))]:write(out/name,o)
    # Full A registry is NOT generated from illustrative SOC values. Only immutable demand identities are recorded here.
    from w9_stage_control import content_digest
    report={'source_content_sha256':content_digest(root),'status':'OFFLINE_WORKLOAD_BINDING_PASS_EXECUTION_BLOCKED','source_manifest_sha256':sha(root/'SHA256SUMS.txt'),'prior_preparation_sha256':PREP,'unchanged_scientific_workloads':len(stable),'rebalanced_tq_preparations':len(fp),'fresh_workload_groups':len(manifest),'fresh_group_counts':dict(Counter(v['stage'] for v in manifest.values())),'model_workload_comparisons':nmodel,'historical_workloads':len(replay),'historical_dual_validations':len(historical_checks),'bound_tq':128,'bound_calibration':384,'bound_conf_c':3072,'conf_a_workload_groups':96,'conf_a_grid_frozen':False,'bound_files_sha256':{p.name:sha(p) for p in out.glob('*.json')},'execution_authorised':False,'simulations_executed':0,'engine_steps_executed':0}
    write(out/'W9_STEP02_LOCAL_REPORT.json',report);print('STATUS:',report['status']);print('REPORT:',out/'W9_STEP02_LOCAL_REPORT.json');print('SHA256:',sha(out/'W9_STEP02_LOCAL_REPORT.json'));print('Simulations executed: 0')
if __name__=='__main__':
    if len(sys.argv)==8 and sys.argv[1]=='child':
        _,_,root,out,n,sc,m,_extra=sys.argv;raise SystemExit('Unexpected extra argument')
    elif len(sys.argv)==7 and sys.argv[1]=='child':
        _,_,root,out,n,sc,m=sys.argv;child(Path(root),Path(out),n,sc,m)
    elif len(sys.argv)==3:parent(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
    else:raise SystemExit('Usage: w9_workloads.py PACKAGE_ROOT NEW_OUTPUT_DIR (offline only)')
