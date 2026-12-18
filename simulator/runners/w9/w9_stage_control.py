"""Candidate approval, stage registry, durable receipt, archive and recovery controller.
This package has an immutable draft lock and will reject all real execution.
Only a later reviewed frozen release may supply an approved lock and stage receipts.
"""
import argparse,concurrent.futures,fcntl,hashlib,json,os,shutil,subprocess,sys,time,zipfile,signal,resource
from pathlib import Path,PurePosixPath
sys.path.insert(0,str(Path(__file__).resolve().parent))
from w9_design import need,calibration,charger,threshold,technical,validate_tq_coverage
from w9_guarded_preparation import check_manifest,sha,read

STAGES=('TQ','CAL','CONF-A','CONF-C')
STAGE_FILES={'TQ':('TQ_BOUND.json',),'CAL':('CAL_BOUND.json',),'CONF-A':('CONF_A_BOUND.json',),'CONF-C':('CONF_C_BOUND.json',)}
RESERVE=5435817984

def stable(o):return json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(b):return hashlib.sha256(b).hexdigest()
def fsync_dir(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def durable(p,o):
    with p.open('xb') as f:f.write(stable(o)+b'\n');f.flush();os.fsync(f.fileno())
    fsync_dir(p.parent)
def safe(root,rel):
    root=Path(root).resolve();p=root/rel;need(p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink(),'Missing/unsafe file '+str(p));return p

def approval_fields(stage,release_sha,registry_sha,previous_sha):
    return {'status':'AUTHOR_APPROVED_STAGE_EXECUTION','stage':stage,'release_sha256':release_sha,'registry_sha256':registry_sha,'preceding_acceptance_sha256':previous_sha,'execution_authorised':True}
def validate_approval(a,stage,release_sha,registry_sha,previous_sha):
    need(a==approval_fields(stage,release_sha,registry_sha,previous_sha),'Approval missing, stale or wrong stage')

def content_digest(root):
    # Exclude the one release activation record; every scientific/code/evidence file remains bound.
    lines=(root/'SHA256SUMS.txt').read_text().splitlines()
    retained=[x for x in lines if x.split(None,1)[1]!='RELEASE_LOCK.json']
    return digest(('\n'.join(sorted(retained))+'\n').encode())

def freeze_fields(root,binding):
    return {'status':'W9_PROTOCOL_FROZEN','source_manifest_sha256':sha(root/'SHA256SUMS.txt'),'binding_report_sha256':sha(binding/'W9_STEP02_LOCAL_REPORT.json'),'protocol_sha256':sha(root/'W9_v0.3_PROTOCOL_DRAFT.md'),'design':'E9-A+C_16_32','maximum_episodes':7424,'execution_authorised':False}

def check_stage_registry(root,binding,stage,rows,verify_workloads=True):
    from w9_workloads import bind
    mf=read(binding/'WORKLOAD_MANIFEST.json');replays=read(binding/'REPLAY_WORKLOADS.json')
    if stage=='TQ':
        draft=read(root/'outputs/TQ_DRAFT.json');need(draft==technical(read(root/'evidence/UTP_replay_references.json'),read(root/'outputs/UM_REPLAY_REFERENCES.json')) and validate_tq_coverage(draft),'TQ design drift');expected=bind(draft,mf)
        for j in expected:
            if j['category']=='TQ_REPLAY':
                r=j['reference'];x=replays[r['job']['network']+'|'+r['execution_id']];j.update(canonical_sha256=x['canonical_sha256'],canonical_workload=x['file'])
    elif stage=='CAL':expected=bind(calibration(),mf)
    elif stage=='CONF-A':expected=bind(threshold(read(binding/'PREDICTION.json')),mf)
    elif stage=='CONF-C':expected=bind(charger(),mf)
    else:raise ValueError('Invalid stage')
    need(rows==expected and len({r['job_id'] for r in rows})==len(rows),'Stage registry drift')
    if verify_workloads:
        for j in rows:
            p=safe(binding,j['canonical_workload']);need(sha(p)==j['canonical_sha256'],'Canonical file hash mismatch')
    return rows

def preceding_acceptance(campaign,binding,stage,rs,deep=True):
    prev=None
    if stage in ('CAL','CONF-A','CONF-C'):
        p=safe(campaign,'TQ/ACCEPTANCE.json');a=read(p);need(a['status']=='TQ_ACCEPTED' and a['release_sha256']==rs and a['jobs']==128,'TQ acceptance missing')
        if deep:verify_campaign(campaign/'TQ',a,read(binding/'TQ_BOUND.json'))
        prev=sha(p)
    if stage=='CONF-A':
        p=safe(campaign,'CAL/ACCEPTANCE.json');a=read(p);need(a['status']=='CAL_ACCEPTED_PREDICTION_FINGERPRINTED' and a['release_sha256']==rs and a['jobs']==384,'Calibration acceptance missing')
        if deep:verify_campaign(campaign/'CAL',a,read(binding/'CAL_BOUND.json'))
        need(a['prediction_sha256']==sha(safe(binding,'PREDICTION.json')) and a['conf_a_sha256']==sha(safe(binding,'CONF_A_BOUND.json')),'Prediction/registry drift');prev=sha(p)
    return prev

def authenticate(root,binding,campaign,stage,release,approval,deep=True):
    root,binding,campaign,release,approval=map(lambda p:Path(p).resolve(),(root,binding,campaign,release,approval))
    check_manifest(root)
    lock=read(root/'RELEASE_LOCK.json')
    need(lock=={'status':'REVIEWED_FROZEN_PACKAGE','execution_gate_enabled':True},'EXECUTION BLOCKED: draft package; review and separate freeze required')
    need(read(release)==freeze_fields(root,binding),'Protocol freeze record mismatch')
    br=read(binding/'W9_STEP02_LOCAL_REPORT.json');need(br['status']=='OFFLINE_WORKLOAD_BINDING_PASS_EXECUTION_BLOCKED' and br['execution_authorised'] is False and br['source_content_sha256']==content_digest(root),'Workload preparation binding')
    for n,h in br['bound_files_sha256'].items():need(sha(safe(binding,n))==h,'Bound file drift '+n)
    need(stage in STAGES,'Unknown stage')
    rows=sum([read(safe(binding,n)) for n in STAGE_FILES[stage]],[]);check_stage_registry(root,binding,stage,rows,verify_workloads=deep);rh=digest(stable(rows));rs=sha(release);prev=None
    prev=preceding_acceptance(campaign,binding,stage,rs,deep)
    validate_approval(read(approval),stage,rs,rh,prev)
    return {'root':str(root),'binding':str(binding),'campaign':str(campaign),'stage':stage,'release':str(release),'approval':str(approval),'release_sha256':rs,'approval_sha256':sha(approval),'registry_sha256':rh,'rows':rows}

def identity_for(a,row):
    return {'w9_stage':a['stage'],'release_sha256':a['release_sha256'],'approval_sha256':a['approval_sha256'],'registry_sha256':a['registry_sha256'],'job':row,'canonical_sha256':row['canonical_sha256'],'local_trial_index':0,'technical_only':a['stage']=='TQ','confirmatory_authorised':a['stage'] in ('CONF-A','CONF-C')}
def check_permit(root,row,identity,permit):
    need(Path(root).resolve()==Path(permit['root']).resolve(),'Worker root mismatch')
    a=authenticate(**{k:permit[k] for k in ('root','binding','campaign','stage','release','approval')},deep=False);need(row in a['rows'] and identity==identity_for(a,row),'Unregistered worker launch');return a

def file_map(root):
    out={}
    for p in sorted(root.rglob('*')):
        need(not p.is_symlink() and (p.is_file() or p.is_dir()),'Unsafe attempt member')
        if p.is_file():out[p.relative_to(root).as_posix()]=sha(p)
    need(bool(out),'Empty attempt');return out

def archive_verify(path,expected):
    with zipfile.ZipFile(path) as z:
        ns=z.namelist();need(len(ns)==len(set(ns)) and set(ns)==set(expected) and z.testzip() is None,'Archive membership/CRC')
        for n in ns:
            p=PurePosixPath(n);need(not p.is_absolute() and '..' not in p.parts,'Unsafe archive member');need(digest(z.read(n))==expected[n],'Archive member mismatch '+n)

def commit(attempt,commits,row,identity,_fault=None):
    # Optional hook is used solely by offline dummy-payload fault tests.
    checkpoint=_fault or (lambda name:None)
    result=read(attempt/'worker_result.json');need(result['status']=='CANDIDATE_TERMINAL_PASS' and result['wrapper_job']==row and result['identity']==identity,'Worker result mismatch')
    need(result['routing_guard']['routing_graph_rejections']==0 and result['routing_guard']['guard_restored'] is True,'Routing guard result')
    if row['category']=='TQ_REPLAY':need(result['replay_parity']['status']=='RESULT_MEMBER_PARITY_PASS','Missing replay parity')
    # Receipts cannot be overwritten. An incomplete temporary commit is preserved and blocks resumption.
    jid=row['job_id'];dest=commits/jid;tmp=commits/('.pending_'+jid);need(not dest.exists() and not tmp.exists(),'Commit already exists');tmp.mkdir();m=file_map(attempt);archive=tmp/'archive.zip';checkpoint('before_archive')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for n in sorted(m):z.write(attempt/n,n)
    with archive.open('rb') as f:os.fsync(f.fileno())
    archive_verify(archive,m);checkpoint('after_archive');receipt={'status':'W9_COMMITTED','job':row,'identity':identity,'archive_sha256':sha(archive),'file_manifest':m,'worker_result_sha256':m['worker_result.json'],'archive_validated':True};durable(tmp/'controller_receipt.json',receipt);checkpoint('after_receipt');os.rename(tmp,dest);fsync_dir(commits);checkpoint('after_rename');return receipt

def audit_commit(folder,row,release_sha=None):
    r=read(folder/'controller_receipt.json');need(r['status']=='W9_COMMITTED' and r['job']==row and r['archive_validated'] is True and r['archive_sha256']==sha(folder/'archive.zip'),'Receipt drift')
    if release_sha is not None:need(r['identity']['release_sha256']==release_sha,'Wrong release receipt')
    archive_verify(folder/'archive.zip',r['file_manifest']);need(r['worker_result_sha256']==r['file_manifest']['worker_result.json'],'Worker result hash drift')
    with zipfile.ZipFile(folder/'archive.zip') as z:res=json.loads(z.read('worker_result.json'))
    need(res['wrapper_job']==row and res['identity']==r['identity'] and res['status']=='CANDIDATE_TERMINAL_PASS','Committed worker identity');return r,res

def verify_campaign(stage_dir,acceptance,rows):
    c=stage_dir/'commits';expected={r['job_id']:r for r in rows};need(set(acceptance['receipt_sha256'])==set(expected) and {p.name for p in c.iterdir()}==set(expected),'Campaign coverage drift')
    for jid,row in expected.items():
        need(sha(c/jid/'controller_receipt.json')==acceptance['receipt_sha256'][jid],'Acceptance receipt drift');audit_commit(c/jid,row,acceptance['release_sha256'])

def run_child(permit_file,row_file,attempt):
    resource.setrlimit(resource.RLIMIT_AS,(WORKER_AS_BYTES,WORKER_AS_BYTES))
    permit=read(permit_file);row=read(row_file);root=Path(permit['root']);a=authenticate(**{k:permit[k] for k in ('root','binding','campaign','stage','release','approval')},deep=False);need(row in a['rows'],'Unregistered job');ident=identity_for(a,row);b=safe(Path(a['binding']),row['canonical_workload']).read_bytes();need(digest(b)==row['canonical_sha256'],'Worker workload changed')
    from w9_worker import run_bound_job
    run_bound_job(root,attempt,row,b,ident,permit)

# Fixed resource settings in candidate; TQ may use fewer than five workers to respect RAM.
WORKER_AS_BYTES=4*1024**3
MEMORY_RESERVE=1024**3

def available_memory():
    values={x.split(':',1)[0]:int(x.split()[1])*1024 for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')}
    available=values['MemAvailable']
    # In a restricted cgroup, host memory is not the job's actual allowance.
    cg=Path('/sys/fs/cgroup');rel=next((x.split(':',2)[2] for x in Path('/proc/self/cgroup').read_text().splitlines() if x.startswith('0::')), '/')
    group=(cg/rel.lstrip('/')).resolve();need(group.is_relative_to(cg),'Invalid cgroup path')
    for d in (group,*[x for x in group.parents if x.is_relative_to(cg)]):
        limit=d/'memory.max';current=d/'memory.current'
        if limit.exists() and current.exists() and limit.read_text().strip()!='max':available=min(available,int(limit.read_text())-int(current.read_text()))
    return max(0,available)

def worker_count(available,peak_rss_bytes=None):
    need(available>0,'Memory unavailable')
    if peak_rss_bytes is not None:
        need(type(peak_rss_bytes) is int and 0<peak_rss_bytes<=WORKER_AS_BYTES,'TQ RSS invalid')
        need(available>=5*peak_rss_bytes*1.25+MEMORY_RESERVE,'Insufficient free RAM for five qualified RSS peaks plus margin')
    n=min(5,max(0,(available-MEMORY_RESERVE)//WORKER_AS_BYTES));need(n>=1,'Insufficient memory for one bounded worker');return n

def run_process_group(command,log,attempt,timeout=900):
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    proc=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,env=env)
    def terminate():
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        proc.wait()
    try:
        rc=proc.wait(timeout=timeout)
        # A normal direct-child exit with a surviving group is also a failure.
        try:os.killpg(proc.pid,0)
        except ProcessLookupError:pass
        else:
            terminate();durable(attempt/'PROCESS_STOP.json',{'status':'SURVIVING_PROCESS_GROUP_KILLED','process_group':proc.pid});raise RuntimeError('Worker left descendants')
        if rc!=0:raise subprocess.CalledProcessError(rc,command)
    except subprocess.TimeoutExpired:
        terminate();durable(attempt/'PROCESS_STOP.json',{'status':'TIMEOUT_PROCESS_GROUP_KILLED','process_group':proc.pid,'timeout_s':timeout});raise
    except BaseException:
        terminate();raise

def reconcile_attempts(sd,rows,identity_by_job):
    """Call under stage lock. Preserve leftovers; only validated committed leftovers can clear automatically."""
    commits=sd/'commits';attempts=sd/'attempts';audit=sd/'reconciled';expected={r['job_id']:r for r in rows};out=[]
    for d in sorted(attempts.iterdir()):
        jid=d.name;need(jid in expected and d.is_dir() and not d.is_symlink(),'Unknown attempt')
        if (commits/jid).is_dir():
            row=expected[jid];r,_=audit_commit(commits/jid,row,identity_by_job[jid]['release_sha256']);need(r['identity']==identity_by_job[jid],'Reconciliation identity drift')
            audit.mkdir(exist_ok=True);dest=audit/jid;need(not dest.exists(),'Reconciled attempt already exists');os.rename(d,dest);fsync_dir(attempts);fsync_dir(audit);out.append({'job_id':jid,'classification':'COMMITTED_LEFTOVER_PRESERVED'})
        else:out.append({'job_id':jid,'classification':'UNCOMMITTED_ATTEMPT_STOP'})
    for d in sorted(commits.glob('.pending_*')):out.append({'job_id':d.name.removeprefix('.pending_'),'classification':'INCOMPLETE_ATOMIC_COMMIT_STOP'})
    if out:
        audit.mkdir(exist_ok=True);durable(audit/('RECONCILIATION_'+str(time.time_ns())+'.json'),out)
    need(not any(x['classification'].endswith('_STOP') for x in out),'Uncommitted/partial attempts: preserve and require explicit adjudication')
    return out

def stage_run(args):
    a=authenticate(args.root,args.binding,args.campaign,args.stage,args.release,args.approval)
    root,binding,campaign=map(Path,(a['root'],a['binding'],a['campaign']));need(campaign.parent==Path.home()/'Downloads' and campaign.name.startswith('W9_') and not campaign.is_symlink() and not campaign.is_relative_to(root),'Unsafe campaign root');campaign.mkdir(exist_ok=True);sd=campaign/args.stage;sd.mkdir(exist_ok=True);attempts=sd/'attempts';commits=sd/'commits';attempts.mkdir(exist_ok=True);commits.mkdir(exist_ok=True)
    permit={k:a[k] for k in ('root','binding','campaign','stage','release','approval')};plan={'permit':permit,'registry_sha256':a['registry_sha256'],'release_sha256':a['release_sha256'],'approval_sha256':a['approval_sha256'],'jobs':a['rows']}
    lock=sd/'controller.lock'
    with lock.open('a+') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (sd/'PLAN.json').exists():need(read(sd/'PLAN.json')==plan,'Resume plan drift')
        else:durable(sd/'PLAN.json',plan)
        need(not (sd/'ACCEPTANCE.json').exists() and not (sd/'COMPLETE.json').exists(),'Already completed stage');reconcile_attempts(sd,a['rows'],{r['job_id']:identity_for(a,r) for r in a['rows']})
        expected={r['job_id']:r for r in a['rows']};done={}
        for d in commits.iterdir():
            need(d.name in expected,'Unknown/partial commit');rr,_=audit_commit(d,expected[d.name],a['release_sha256']);need(rr['identity']==identity_for(a,expected[d.name]),'Resume identity drift');done[d.name]=sha(d/'controller_receipt.json')
        peak=None if a['stage']=='TQ' else read(campaign/'TQ/ACCEPTANCE.json')['peak_worker_rss_bytes'];workers=worker_count(available_memory(),peak);pending=[r for r in a['rows'] if r['job_id'] not in done];need(os.cpu_count()>=6 and len(os.sched_getaffinity(0))>=6,'CPU requirement');need(shutil.disk_usage(campaign).free>RESERVE+1024**3,'Disk reserve')
        def execute(row):
            need(shutil.disk_usage(campaign).free>RESERVE+1024**3,'Disk reserve');p=attempts/row['job_id'];p.mkdir();durable(p/'permit.json',permit);durable(p/'job.json',row);work=p/'work';work.mkdir()
            with (p/'worker.log').open('xb') as log:
                run_process_group([sys.executable,'-I','-B','-u',str(Path(__file__).resolve()),'child',str(p/'permit.json'),str(p/'job.json'),str(work)],log,p)
            # Include worker log and immutable job/permit alongside archived scientific data.
            for n in ('permit.json','job.json','worker.log'):shutil.copyfile(p/n,work/n)
            commit(work,commits,row,identity_for(a,row));shutil.rmtree(p);return row['job_id'],sha(commits/row['job_id']/'controller_receipt.json')
        # Bounded five workers; no new jobs submitted after a failure is observed.
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            jobs=iter(pending);active={pool.submit(execute,r):r for r in itertools_islice(jobs,workers)}
            while active:
                completed,_=concurrent.futures.wait(active,return_when=concurrent.futures.FIRST_COMPLETED)
                for task in completed:
                    active.pop(task);jid,h=task.result();done[jid]=h;print(jid,'COMMITTED',len(done),'/',len(expected),flush=True)
                for r in itertools_islice(jobs,len(completed)):active[pool.submit(execute,r)]=r
        need(set(done)==set(expected),'Incomplete campaign');durable(sd/'COMPLETE.json',{'status':'W9_STAGE_COMPLETE_ACCEPTANCE_PENDING','stage':a['stage'],'release_sha256':a['release_sha256'],'jobs':len(done),'receipt_sha256':done})

def itertools_islice(it,n):
    import itertools
    return list(itertools.islice(it,n))

def main():
    if len(sys.argv)==5 and sys.argv[1]=='child':run_child(Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]));return
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['verify','run']);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--binding',type=Path);p.add_argument('--campaign',type=Path);p.add_argument('--stage',choices=STAGES);p.add_argument('--release',type=Path);p.add_argument('--approval',type=Path);args=p.parse_args()
    if args.mode=='verify':print(json.dumps({'status':'OFFLINE_REVIEW_ONLY','manifest_entries':check_manifest(args.root),'release_lock':read(args.root/'RELEASE_LOCK.json'),'execution_authorised':False}));return
    need(all(getattr(args,k) is not None for k in ('binding','campaign','stage','release','approval')),'Explicit stage authorization inputs required');stage_run(args)
if __name__=='__main__':main()
