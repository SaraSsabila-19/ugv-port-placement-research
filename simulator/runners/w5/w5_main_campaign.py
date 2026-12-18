#!/usr/bin/env python3
"""W5 main campaign release candidate. Qualification only until explicit approved release.
A single launch runs stages in order; no automatic retries or partial inference.
"""
import argparse, collections, fcntl, hashlib, json, math, os, shutil, signal, subprocess, sys, tempfile, time, zipfile
from pathlib import Path, PurePosixPath
import w5_confirmatory_preflight as p
import w5_main_release_worker as worker
from w5_main_integration_check import w,v,h,parallel,need
import w5_main_integration_check as i
import w5a_integrated_controller_draft as ctl
import w5a_resource_benchmark as bm
KEYS=(*p.KEYS,'preflight_root')
PREFLIGHT='c618a107eec438a166d9602007353cb4b243cc0b256923fbeb3e846bed907740'
BIND='e0985a9294393b8f56b16ced0c85d7174a2c21dcadb7f3dbd0261dc27440c343'
SUMMARY='c37aaa40bd284963a070602d34d2a01827d6e6fa730704c6b46e0b2a7f945c85'
WORKERS=5; LIMIT=900; BUFFER=128*1024**2
APPROVAL_TEXT='I approve the fixed-budget 7248-job W5 confirmatory release, the specified analysis protocol and precision limitations, the queue-pressure intervention and five-worker execution. W5A and technical runs are excluded from confirmatory inference. No outcome-dependent changes or automatic retries.'
MODULES=(p,worker,i,w,v,h,parallel,ctl,bm,i.q)

def bound(a,d):
    root=a.preflight_root; path=root/'W5_MAIN_WORKLOAD_BINDINGS_DRAFT.json';summary=root/'preflight_summary.json'
    need(w.sha(path)==BIND and w.sha(summary)==SUMMARY,'Preflight fingerprint drift')
    x=w.read(path); r=w.read(summary);need(x['status']=='DRAFT_EXECUTION_BLOCKED' and x['confirmatory_execution_authorised'] is False and r['confirmatory_engine_runs']==0 and r['binding_sha256']==BIND,'Preflight scope')
    need([b['job'] for b in x['job_bindings']]==d['jobs'],'Binding identity')
    groups={}
    for b in x['job_bindings']:
        j=b['job'];name='canonical_workloads/'+j['workload_group'].replace('|','_')+'.csv';need(b['canonical_file']==name,'Unsafe canonical path')
        pair=(name,b['canonical_sha256']);need(groups.setdefault(j['workload_group'],pair)==pair,'Workload group drift')
    need(len(groups)==len({h for _,h in groups.values()})==540,'Workload count')
    for name,digest in groups.values():need(w.sha(root/name)==digest,'Bound workload drift '+name)
    return [{**b,'canonical_workload':str(root/b['canonical_file'])} for b in x['job_bindings']]

def qualification(a,r):
    result=[]
    for x in r['results']:
        old=x['job']
        if old['id'][-2:] not in ('00','01','04'):continue
        j={**old,'id':old['id'].replace('W5TECH','W5QUAL'),'seed_index':7}
        path=a.integration_root/old['id']/'runtime'/'canonical_expected.csv'
        need(w.sha(path)==x['canonical_sha256'],'Qualification workload drift')
        result.append({'job':j,'canonical_workload':str(path),'canonical_sha256':x['canonical_sha256'],'reference_id':old['id'],'reference_report_sha256':x['report_sha256']})
    need(len(result)==6,'Qualification matrix');return sorted(result,key=lambda b:b['job']['id'])

def release_object(a,c,d,r,bs,qs):
    return {'kind':'W5_MAIN_RELEASE_CANDIDATE','status':'AWAITING_QUALIFICATION_AND_EXPLICIT_APPROVAL','confirmatory_execution_authorised':False,'jobs':7248,'stage_counts':{'W5B':3456,'W5CD':3024,'W5E':768},'seed_count':154,'workloads':540,'workers':WORKERS,'timeout_wall_s':LIMIT,'max_sim_s':i.MAX_SIM,'disk_reserve_bytes':c['disk_reserve_bytes'],'buffer_bytes':BUFFER,'memory_floor_bytes':768*1024**2,'automatic_retries':False,'sample_sizes_fixed_on_approval':True,'pilot_excluded_from_inference':True,'analysis_protocol_sha256':i.PROTOCOL,'analysis_code_sha256':PREFLIGHT,'design_sha256':i.DESIGN,'bindings_sha256':BIND,'preflight_summary_sha256':SUMMARY,'paths':{k:str(getattr(a,k)) for k in KEYS},'campaign_root':str(a.output),'qualification_root':str(a.qualification),'implementation_sha256':{**{m.__name__:w.sha(Path(m.__file__)) for m in MODULES},'controller':w.sha(Path(__file__))},'qualification_bindings':qs,'approval_text_required':APPROVAL_TEXT,'storage_policy':'Full new attempt compressed; byte-round-trip checked, fsynced, then transient source removed. Existing research untouched.','analysis_scope':'Fixed seed budgets; protocol draft becomes binding on separate approval. No additional significance tests.'}

def check_modules(rel):
    need(rel['implementation_sha256']=={**{m.__name__:w.sha(Path(m.__file__)) for m in MODULES},'controller':w.sha(Path(__file__))},'Implementation drift')

def identity(b,relhash,planhash,approved):
    return {'job':b['job'],'canonical_sha256':b['canonical_sha256'],'release_sha256':relhash,'plan_sha256':planhash,'registered_seed_index':b['job']['seed_index'],'local_trial_index':0,'technical_only':not approved,'confirmatory_authorised':approved,'excluded_from_inference':not approved,'policy_sha256':i.POLICY,'original_app_sha256':w.RAW,'guarded_app_sha256':w.GUARDED}

def fsync_file(path):
    with path.open('rb') as f:os.fsync(f.fileno())

def check_zip(path,manifest):
    with zipfile.ZipFile(path) as z:
        names=z.namelist();need(len(names)==len(set(names))==len(manifest) and set(names)==set(manifest),'ZIP membership drift')
        for name,digest in manifest.items():
            pure=PurePosixPath(name);need(not pure.is_absolute() and '..' not in pure.parts and '\\' not in name,'Unsafe ZIP path')
            need(w.digest(z.read(name))==digest,'ZIP member hash drift '+name)

def compress(raw,target):
    manifest=v.manifest(raw);need('controller_receipt.json' not in manifest,'Nested receipt')
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in manifest:z.write(raw/name,name)
    check_zip(target,manifest);fsync_file(target);ctl.fsdir(target.parent)
    return manifest

def audit_raw(a,history,b,raw,ident):
    j=b['job']; out=raw/'runtime';r=w.read(out/'technical_report.json');payload=w.read(out/'prepared_job.json');payload['canonical']=(out/'canonical_expected.csv').read_bytes()
    folder=out/j['scenario']/'results'/j['id'];need(r['status']=='W5_RELEASE_ARCHIVE_PASS' and r['job']==j and r['confirmatory_execution_authorised'] is ident['confirmatory_authorised'],'Report scope')
    need(payload['settings']['network_validation']==ident and payload['canonical']==Path(b['canonical_workload']).read_bytes() and w.digest(payload['canonical'])==b['canonical_sha256'],'Payload binding')
    need((out/'historical_source_expectation.json').is_file(),'Historical validator source expectation missing')
    need(v.manifest(folder)==r['archive_manifest'],'Archive manifest mismatch');rec=i.validate(history,out,folder,j,payload,ident);need(rec==r['validation'],'Dual validation mismatch')
    if 'reference_id' in b:
        ref=a.integration_root/b['reference_id']/'runtime'/'technical_report.json';need(w.sha(ref)==b['reference_report_sha256'],'Reference report drift');old=w.read(ref)
        need(rec['core']==old['validation']['core'] and r['selector_counts']==old['selector_counts'],'Qualification replay drift')
    return r

def receipt_data(b,ident,manifest,z,r,wall):
    return {'kind':'W5_MAIN_COMPRESSED_COMMIT','job':b['job'],'identity':ident,'archive_sha256':w.sha(z),'archive_bytes':z.stat().st_size,'file_manifest':manifest,'core':r['validation']['core'],'selector_counts':r['selector_counts'],'peak_rss_KiB':r['peak_rss_KiB'],'controller_wall_s':wall,'archive_validated':True}

def audit_commit(a,history,b,folder,ident,deep=True):
    need(folder.is_dir() and not folder.is_symlink() and set(x.name for x in folder.iterdir())=={'archive.zip','controller_receipt.json'},'Invalid committed folder')
    r=w.read(folder/'controller_receipt.json');z=folder/'archive.zip';need(r['kind']=='W5_MAIN_COMPRESSED_COMMIT' and r['job']==b['job'] and r['identity']==ident and r['archive_validated'] is True and r['archive_sha256']==w.sha(z) and r['archive_bytes']==z.stat().st_size,'Commit receipt drift')
    if deep:
        check_zip(z,r['file_manifest'])
        with tempfile.TemporaryDirectory(prefix='w5_revalidate_',dir=a.output.parent) as tmp:
            raw=Path(tmp);with_zip=zipfile.ZipFile(z)
            try:
                for name in r['file_manifest']:
                    dest=raw/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(with_zip.read(name))
            finally:with_zip.close()
            rr=audit_raw(a,history,b,raw,ident);need(r==receipt_data(b,ident,r['file_manifest'],z,rr,r['controller_wall_s']),'Revalidation receipt mismatch')
    return r

def approval_object(a,rel):
    q=a.qualification/'campaign_summary.json'
    need(q.is_file(),'Qualification summary missing')
    r=w.read(q);need(r['status']=='W5_QUALIFICATION_COMPLETE_CONFIRMATORY_BLOCKED' and r['jobs_completed']==6 and r['confirmatory_jobs_executed']==0 and r['release_sha256']==w.sha(a.release),'Qualification status mismatch')
    return {'kind':'W5_MAIN_EXPLICIT_APPROVAL','release_sha256':w.sha(a.release),'qualification_sha256':w.sha(q),'approval_text':APPROVAL_TEXT,'confirmatory_execution_authorised':True,'job_count':7248}

def approve_check(a,rel):
    need(a.approval is not None and a.approval.is_file() and not a.approval.is_symlink(),'Separate explicit confirmatory approval required')
    need(w.read(a.approval)==approval_object(a,rel),'Approval scope mismatch')
    return w.sha(a.approval)

def plan_object(a,bs,approved,approval_hash):
    return {'release_sha256':w.sha(a.release),'approval_sha256':approval_hash,'confirmatory_authorised':approved,'job_ids':[b['job']['id'] for b in bs],'workers':WORKERS,'timeout_wall_s':LIMIT}

def commit_set(root,bs):
    need(not list((root/'attempts').iterdir()),'Unresolved attempt; preserve and inspect')
    allowed={b['job']['id'] for b in bs};present={x.name for x in (root/'commits').iterdir()};need(present<=allowed,'Unknown commit')
    # Parallel commits may be out of order within a stage, never across a stage barrier.
    if len(bs)==7248:
        missing=False
        for stage in ('W5B','W5CD','W5E'):
            ids={b['job']['id'] for b in bs if b['job']['stage']==stage}
            need(not missing or not present&ids,'Cross-stage commit gap');missing=missing or not ids<=present
    return present

def controller(a,c,history,d,rel,bs,approved):
    root=a.output if approved else a.qualification;ah=approve_check(a,rel) if approved else None
    root.mkdir(exist_ok=True);need(root.is_dir() and not root.is_symlink(),'Unsafe workspace');need(not (root/'controller.lock').is_symlink(),'Unsafe lock')
    with (root/'controller.lock').open('a+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for name in ('attempts','commits'):
            sub=root/name;sub.mkdir(exist_ok=True);need(sub.is_dir() and not sub.is_symlink(),'Unsafe subdirectory')
        pp=root/'plan.json';plan=plan_object(a,bs,approved,ah)
        if not pp.exists():need(not list((root/'attempts').iterdir()) and not list((root/'commits').iterdir()),'Missing plan');v.durable(pp,plan)
        need(not pp.is_symlink() and w.read(pp)==plan,'Plan drift');ph=w.sha(pp);rh=w.sha(a.release)
        present=commit_set(root,bs);records={}
        for b in bs:
            jid=b['job']['id']
            if jid in present:records[jid]=audit_commit(a,history,b,root/'commits'/jid,identity(b,rh,ph,approved));
        print('REVALIDATED EXISTING COMMITS:',len(records),flush=True)
        max_bytes=max([461819]+([w.read(a.qualification/'campaign_summary.json')['max_compressed_bytes']] if approved else [])+[x['archive_bytes'] for x in records.values()]);active={}
        def gate():
            need(parallel.memory()[0]>=rel['memory_floor_bytes'],'Available RAM threshold')
            free=shutil.disk_usage(root).free;remaining=len(bs)-len(records)
            need(free>=rel['disk_reserve_bytes']+BUFFER+math.ceil(1.5*max_bytes*remaining),'Storage projection threshold')
        def launch(b):
            jid=b['job']['id'];attempt=root/'attempts'/jid;attempt.mkdir();raw=attempt/'raw';raw.mkdir();ident=identity(b,rh,ph,approved);v.durable(raw/'attempt.json',{'identity':ident,'binding':b})
            cmd=[sys.executable,'-B',str(Path(__file__).resolve()),'--mode','child','--job-id',jid,'--child-scope','main' if approved else 'qualification','--release',str(a.release),'--output',str(a.output),'--qualification',str(a.qualification)]
            if approved:cmd+=['--approval',str(a.approval)]
            for k in KEYS:cmd+=['--'+k.replace('_','-'),str(getattr(a,k))]
            log=(raw/'worker.log').open('xb');t=time.monotonic()
            try:proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,cwd=raw,start_new_session=True,pass_fds=(lock.fileno(),),env={**os.environ,**parallel.ENV,'W5_MAIN_PARENT':str(os.getpid()),'W5_MAIN_LOCK':str(lock.fileno()),'W5_MAIN_RELEASE':rh})
            except BaseException:log.close();raise
            active[jid]=(proc,log,t,b,attempt,ident);print('START',jid,flush=True)
        try:
            stages=('W5B','W5CD','W5E') if approved else ('qualification',)
            for stage in stages:
                pending=collections.deque(b for b in bs if b['job']['id'] not in records and (not approved or b['job']['stage']==stage))
                while pending or active:
                    gate()
                    while pending and len(active)<WORKERS:launch(pending.popleft())
                    for jid,(proc,log,t,b,attempt,ident) in list(active.items()):
                        if proc.poll() is None:need(time.monotonic()-t<LIMIT,'Timeout '+jid);continue
                        log.flush();os.fsync(log.fileno());log.close();active.pop(jid);need(proc.returncode==0,'Worker failure '+jid)
                        raw=attempt/'raw';r=audit_raw(a,history,b,raw,ident);z=attempt/'archive.zip';manifest=compress(raw,z);wall=time.monotonic()-t
                        rec=receipt_data(b,ident,manifest,z,r,wall);v.durable(attempt/'controller_receipt.json',rec);shutil.rmtree(raw);ctl.fsdir(attempt)
                        dest=root/'commits'/jid;need(not dest.exists(),'Duplicate commit');attempt.rename(dest);ctl.fsdir(dest.parent);ctl.fsdir(attempt.parent)
                        records[jid]=rec;max_bytes=max(max_bytes,rec['archive_bytes']);print('COMMITTED',len(records),'/',len(bs),jid,flush=True)
                    if active:time.sleep(.2)
                print('STAGE COMPLETE',stage,flush=True)
        finally:
            for proc,log,t,b,attempt,ident in active.values():
                if proc.poll() is None:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                proc.wait();log.close()
        need(len(records)==len(bs) and commit_set(root,bs)==set(records),'Incomplete campaign')
        # Final table derives only from validated compressed receipts, never worker stdout.
        rows=[]
        for b in bs:
            jid=b['job']['id'];r=audit_commit(a,history,b,root/'commits'/jid,identity(b,rh,ph,approved),deep=False);need(r==records[jid],'Final receipt drift');core=r['core'];need(core['canonical_sha256']==b['canonical_sha256'],'Final workload mismatch')
            rows.append({'id':jid,'job':b['job'],'synthetic':False,'archive_validated':True,'canonical_sha256':core['canonical_sha256'],'completed_requests':core['completed_requests'],'unserved_requests':core['unserved_requests']})
        def output(name,obj):
            dest=root/name
            if dest.exists():need(w.read(dest)==obj,'Final output drift '+name)
            else:v.durable(dest,obj)
        if approved:output('endpoint_table.json',rows);output('primary_analysis.json',p.analyze(d,rows))
        report={'status':'W5_MAIN_COMPLETE' if approved else 'W5_QUALIFICATION_COMPLETE_CONFIRMATORY_BLOCKED','jobs_completed':len(bs),'confirmatory_jobs_executed':len(bs) if approved else 0,'release_sha256':rh,'approval_sha256':ah,'plan_sha256':ph,'receipt_sha256':{jid:w.sha(root/'commits'/jid/'controller_receipt.json') for jid in sorted(records)},'max_compressed_bytes':max(x['archive_bytes'] for x in records.values()),'total_compressed_bytes':sum(x['archive_bytes'] for x in records.values()),'pilot_jobs_rerun':0}
        output('campaign_summary.json',report);print(json.dumps({k:v for k,v in report.items() if k!='receipt_sha256'},indent=2),flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in (*KEYS,'release','output','qualification'):parser.add_argument('--'+k.replace('_','-'),type=Path,required=True)
    parser.add_argument('--mode',choices=('prepare','qualify','run','child'),required=True);parser.add_argument('--approval',type=Path);parser.add_argument('--job-id');parser.add_argument('--child-scope',choices=('main','qualification'));a=parser.parse_args()
    for k in (*KEYS,'release','output','qualification','approval'):
        x=getattr(a,k)
        if x is not None:need(not x.is_symlink(),'Symlink argument '+k);setattr(a,k,x.resolve())
    need(not any(x.is_relative_to(y) for x in (a.output,a.qualification,a.release) for y in (a.kit,a.candidate,a.w2,a.um,a.integration_root,a.preflight_root)),'Unsafe output path')
    need(not a.output.is_relative_to(a.qualification) and not a.qualification.is_relative_to(a.output) and not a.release.is_relative_to(a.output) and not a.release.is_relative_to(a.qualification),'Overlapping paths')
    need(w.sha(Path(p.__file__))==PREFLIGHT,'Preflight code drift')
    if a.mode=='child':
        need(os.environ.get('W5_MAIN_PARENT')==str(os.getppid()) and os.environ.get('W5_MAIN_RELEASE')==w.sha(a.release),'Controller-only child');rel=w.read(a.release);check_modules(rel)
        approved=a.child_scope=='main';root=a.output if approved else a.qualification;fd=int(os.environ['W5_MAIN_LOCK']);need(os.fstat(fd).st_ino==(root/'controller.lock').stat().st_ino,'Wrong lock');fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if approved:approve_check(a,rel)
        else:need(a.approval is None,'Qualification must not use approval')
        pp=root/'plan.json';plan=w.read(pp);need(plan['confirmatory_authorised'] is approved and plan['release_sha256']==w.sha(a.release) and a.job_id in plan['job_ids'],'Child plan scope')
        if approved:
            x=a.preflight_root/'W5_MAIN_WORKLOAD_BINDINGS_DRAFT.json';need(w.sha(x)==BIND,'Binding drift');bs=[{**b,'canonical_workload':str(a.preflight_root/b['canonical_file'])} for b in w.read(x)['job_bindings'] if b['job']['id']==a.job_id]
        else:bs=[b for b in rel['qualification_bindings'] if b['job']['id']==a.job_id]
        need(len(bs)==1,'Unknown child');b=bs[0];ident=identity(b,w.sha(a.release),w.sha(pp),approved);raw=root/'attempts'/a.job_id/'raw';need(w.read(raw/'attempt.json')=={'identity':ident,'binding':b},'Child attempt binding')
        c=w.read_contract(a.contract);history=h.historical_bytes(a.historical);worker.worker(a,c,history,b,raw/'runtime',ident);return
    c,history,d,groups,r=p.verify(a);bs=bound(a,d);qs=qualification(a,r);rel=release_object(a,c,d,r,bs,qs)
    need(len(os.sched_getaffinity(0))>=6,'Six CPUs required')
    if a.mode=='prepare':
        need(a.approval is None and not a.release.exists() and not a.output.exists() and not a.qualification.exists(),'Fresh nonexecuting release required');p.analysis_tests(d);v.durable(a.release,rel);print('RELEASE CANDIDATE',w.sha(a.release),flush=True);return
    need(w.read(a.release)==rel,'Release drift')
    if a.mode=='qualify':need(a.approval is None and not a.output.exists(),'Qualification only');controller(a,c,history,d,rel,qs,False);return
    ah=approve_check(a,rel)
    qplan=a.qualification/'plan.json';need(w.read(qplan)==plan_object(a,qs,False,None),'Qualification plan drift')
    qsummary=w.read(a.qualification/'campaign_summary.json');need(commit_set(a.qualification,qs)=={b['job']['id'] for b in qs},'Qualification incomplete')
    for b in qs:
        folder=a.qualification/'commits'/b['job']['id'];need(w.sha(folder/'controller_receipt.json')==qsummary['receipt_sha256'][b['job']['id']],'Qualification receipt drift');audit_commit(a,history,b,folder,identity(b,w.sha(a.release),w.sha(qplan),False))
    controller(a,c,history,d,rel,bs,True)

if __name__=='__main__':main()
