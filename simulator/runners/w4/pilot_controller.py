"""Pilot-only serial runner. No automatic retry of scientific or operational failures."""
from pilot_contract import *
from controller_primitives import files,fsdir,write as durable
import argparse,fcntl,os,subprocess,signal,shutil,uuid,time,math
from pathlib import Path

def receipt(d,j,plan_hash):
    return {'kind':'W4_PILOT_COMPLETION','job':j,'plan_sha256':plan_hash,'pilot_only':True,'confirmatory_completion':False,'files':files(d,('controller_receipt.json',))}
def check_prefix(root,plan,ah):
    from pilot_worker import identity
    from pilot_validate import validate
    dirs=sorted((root/'commits').iterdir());need(len(dirs)<=96,'Too many commits');matched={}
    for d,j in zip(dirs,plan['jobs']):
        need(d.is_dir() and not d.is_symlink() and d.name==j['id'],'Noncontiguous commit prefix');need(read(d/'controller_receipt.json')==receipt(d,j,sha(root/'plan.json')),'Committed files/identity changed')
        r=validate(d,j,identity(j,ah));need(r==read(d/'scientific_record.json'),'Scientific record drift');key=(j['seed_index'],j['scenario']);need(matched.setdefault(key,r['canonical_sha256'])==r['canonical_sha256'],'Matched demand drift')
    return len(dirs),matched

def disk_guard(root,n,remaining):
    free=shutil.disk_usage(root).free;need(free>=5*1024**3+64*1024**2,'Disk reserve reached')
    if n>=24:
        used=sum(f.stat().st_blocks*512 for d in sorted((root/'commits').iterdir())[:24] for f in d.rglob('*') if f.is_file());need(free>=5*1024**3+1.25*used/24*remaining,'Pilot capacity projection exceeds disk')
def run(source,w2,root,approval):
    release=verify_release();ah=approve(approval);need(root==(Path.home()/'Downloads'/release['workspace_name']).resolve() and root.parent.is_dir() and all(not root.is_relative_to(k) for k in (source,w2,HERE)),'Unsafe workspace')
    from pilot_worker import identity
    from pilot_validate import validate
    from production_worker import startup
    startup.static(source,w2)
    need(sha(w2/'validator_w2.py')==sha(HERE/'frozen_validator.py'),'Frozen validator mismatch')
    if not root.exists():need(shutil.disk_usage(root.parent).free>=release['initial_free_bytes'],'Initial disk gate');root.mkdir()
    need(root.is_dir() and not root.is_symlink(),'Unsafe workspace')
    with (root/'controller.lock').open('a+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for name in ('attempts','commits'):
            d=root/name;d.mkdir(exist_ok=True);need(d.is_dir() and not d.is_symlink(),'Unsafe directory')
        plan={'release_sha256':sha(RELEASE),'approval_sha256':ah,'jobs':release['jobs'],'source_root':str(source),'w2_root':str(w2),'pilot_only':True};pp=root/'plan.json'
        if not pp.exists():
            need(not list((root/'commits').iterdir()) and not list((root/'attempts').iterdir()),'Missing plan in nonempty workspace');durable(pp,plan)
        need(read(pp)==plan and not pp.is_symlink(),'Plan drift');need(not list((root/'attempts').iterdir()),'Unresolved attempt: audit before retry')
        start,matched=check_prefix(root,plan,ah)
        for i,j in enumerate(plan['jobs'][start:],start):
            disk_guard(root,i,96-i);d=root/'attempts'/f"{j['id']}-{uuid.uuid4().hex}";d.mkdir();fsdir(d.parent);durable(d/'attempt.json',{'job':j,'plan_sha256':sha(pp),'pilot_only':True})
            print(f'Pilot job {i+1}/96: {j["scenario"]} {j["cell"]} {j["algorithm"]}',flush=True)
            cmd=[sys.executable,'-B',str(HERE/'pilot_worker.py'),'--source-root',str(source),'--w2-root',str(w2),'--case',str(d),'--job-id',j['id'],'--approval',str(approval)]
            env={**os.environ,'R1819_CONTROLLER_PID':str(os.getpid()),'R1819_LOCK_FD':str(lock.fileno())}
            with (d/'worker.log').open('xb') as log:
                proc=subprocess.Popen(cmd,cwd=d,stdout=log,stderr=subprocess.STDOUT,env=env,start_new_session=True,pass_fds=(lock.fileno(),))
                try:rc=proc.wait(timeout=release['timeout_wall_s'])
                except BaseException:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    proc.wait();raise
                finally:log.flush();os.fsync(log.fileno())
            need(rc==0,'Pilot worker failed; preserve '+str(d))
            r=validate(d,j,identity(j,ah));need(r==read(d/'scientific_record.json'),'Scientific record mismatch');key=(j['seed_index'],j['scenario']);need(matched.setdefault(key,r['canonical_sha256'])==r['canonical_sha256'],'Matched demand mismatch')
            for f in d.rglob('*'):
                if f.is_file():
                    with f.open('rb') as h:os.fsync(h.fileno())
            for sub in sorted((f for f in d.rglob('*') if f.is_dir()),key=lambda f:len(f.parts),reverse=True):fsdir(sub)
            durable(d/'controller_receipt.json',receipt(d,j,sha(pp)));dest=root/'commits'/j['id'];need(not dest.exists(),'Duplicate commit');d.rename(dest);fsdir(root/'commits');fsdir(root/'attempts');print('PASS committed',j['id'],flush=True)
        end,matched=check_prefix(root,plan,ah);need(end==96 and len(matched)==12 and len(set(matched.values()))==12,'Pilot completeness');startup.check_hashes(w2)
        sizes=[sum(f.stat().st_blocks*512 for f in d.rglob('*') if f.is_file()) for d in sorted((root/'commits').iterdir())];free=shutil.disk_usage(root).free;projected=math.ceil(1.25*sum(sizes)/len(sizes)*3072)
        report={'status':'W4_PILOT_COMPLETED_CONFIRMATORY_BLOCKED','pilot_jobs':96,'pilot_seeds':4,'matched_workloads':12,'receipt_sha256':{d.name:sha(d/'controller_receipt.json') for d in sorted((root/'commits').iterdir())},'release_sha256':sha(RELEASE),'approval_sha256':ah,'confirmatory_authorised':False,'confirmatory_jobs_executed':0,'pilot_excluded_from_inference':True,'pilot_allocated_bytes':sum(sizes),'largest_job_bytes':max(sizes),'free_bytes':free,'projected_confirmatory_bytes_uncompressed_with_25pct_buffer':projected,'uncompressed_capacity_gate_pass':free>=5*1024**3+projected}
        out=root/'pilot_report.json'
        if out.exists():need({k:v for k,v in read(out).items() if k not in ('free_bytes','uncompressed_capacity_gate_pass')}=={k:v for k,v in report.items() if k not in ('free_bytes','uncompressed_capacity_gate_pass')},'Existing pilot report differs')
        else:durable(out,report)
        print(report['status'],flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--source-root',type=Path,required=True);a.add_argument('--w2-root',type=Path,required=True);a.add_argument('--workspace',type=Path,required=True);a.add_argument('--approval',type=Path,required=True);x=a.parse_args();run(x.source_root.resolve(strict=True),x.w2_root.resolve(strict=True),x.workspace.resolve(),x.approval.resolve())
