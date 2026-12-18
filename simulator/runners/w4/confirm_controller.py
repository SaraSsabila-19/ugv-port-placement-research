"""Confirmatory-only serial runner. No automatic retry of scientific or operational failures."""
from confirm_contract import *
from controller_primitives import files,fsdir,write as durable
import argparse,fcntl,os,subprocess,signal,shutil,uuid,time,math
from pathlib import Path

def receipt(d,j,plan_hash):
    return {'kind':'W4_CONFIRMATORY_COMPLETION','job':j,'plan_sha256':plan_hash,'pilot_only':False,'confirmatory_completion':True,'files':files(d,('controller_receipt.json',))}
def check_prefix(root,plan,ah):
    from confirm_worker import identity
    from confirm_validate import validate
    dirs=sorted((root/'commits').iterdir());need(len(dirs)<=N,'Too many commits');matched={}
    for d,j in zip(dirs,plan['jobs']):
        need(d.is_dir() and not d.is_symlink() and d.name==j['id'],'Noncontiguous commit prefix');need(read(d/'controller_receipt.json')==receipt(d,j,sha(root/'plan.json')),'Committed files/identity changed')
        r=validate(d,j,identity(j,ah));need(r==read(d/'scientific_record.json'),'Scientific record drift');key=(j['seed_index'],j['scenario']);need(matched.setdefault(key,r['canonical_sha256'])==r['canonical_sha256'],'Matched demand drift')
    return len(dirs),matched

def allocated(d):return sum(f.stat().st_blocks*512 for f in d.rglob('*') if f.is_file())
def disk_guard(root,n,remaining,sizes,pilot_max):
    free=shutil.disk_usage(root).free;need(free>=RESERVE,'Disk reserve reached')
    # Use conservative largest pilot/current job rather than just the pilot mean.
    bound=max([pilot_max]+sizes);need(free>=RESERVE+math.ceil(1.25*bound*remaining),'Confirmatory capacity projection exceeds disk')
def run(source,w2,root,approval,pilot_root):
    release=verify_release();ah=approve(approval);
    from audit_pilot import audit
    evidence=audit(source,w2,pilot_root,require_full_capacity=False);need(evidence['pilot_jobs_revalidated']==96,'Pilot audit incomplete');need(root==(Path.home()/'Downloads'/release['workspace_name']).resolve() and root.parent.is_dir() and all(not root.is_relative_to(k) for k in (source,w2,HERE)),'Unsafe workspace')
    from confirm_worker import identity
    from confirm_validate import validate
    from production_worker import startup
    startup.static(source,w2)
    need(sha(w2/'validator_w2.py')==sha(HERE/'frozen_validator.py'),'Frozen validator mismatch')
    if not root.exists():need(shutil.disk_usage(root.parent).free>=release['initial_free_bytes'],'Initial disk gate');root.mkdir()
    need(root.is_dir() and not root.is_symlink(),'Unsafe workspace')
    with (root/'controller.lock').open('a+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for name in ('attempts','commits'):
            d=root/name;d.mkdir(exist_ok=True);need(d.is_dir() and not d.is_symlink(),'Unsafe directory')
        plan={'release_sha256':sha(RELEASE),'approval_sha256':ah,'jobs':release['jobs'],'source_root':str(source),'w2_root':str(w2),'pilot_only':False};pp=root/'plan.json'
        if not pp.exists():
            need(not list((root/'commits').iterdir()) and not list((root/'attempts').iterdir()),'Missing plan in nonempty workspace');durable(pp,plan)
        need(read(pp)==plan and not pp.is_symlink(),'Plan drift');need(not list((root/'attempts').iterdir()),'Unresolved attempt: audit before retry')
        start,matched=check_prefix(root,plan,ah);sizes=[allocated(d) for d in sorted((root/'commits').iterdir())]
        for i,j in enumerate(plan['jobs'][start:],start):
            disk_guard(root,i,N-i,sizes,evidence['largest_job_bytes']);d=root/'attempts'/f"{j['id']}-{uuid.uuid4().hex}";d.mkdir();fsdir(d.parent);durable(d/'attempt.json',{'job':j,'plan_sha256':sha(pp),'pilot_only':False})
            print(f'Confirmatory job {i+1}/{N}: {j["scenario"]} {j["cell"]} {j["algorithm"]}',flush=True)
            cmd=[sys.executable,'-B',str(HERE/'confirm_worker.py'),'--source-root',str(source),'--w2-root',str(w2),'--case',str(d),'--job-id',j['id'],'--approval',str(approval)]
            env={**os.environ,'R1820_CONTROLLER_PID':str(os.getpid()),'R1820_LOCK_FD':str(lock.fileno())}
            with (d/'worker.log').open('xb') as log:
                proc=subprocess.Popen(cmd,cwd=d,stdout=log,stderr=subprocess.STDOUT,env=env,start_new_session=True,pass_fds=(lock.fileno(),))
                try:rc=proc.wait(timeout=release['timeout_wall_s'])
                except BaseException:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    proc.wait();raise
                finally:log.flush();os.fsync(log.fileno())
            need(rc==0,'Confirmatory worker failed; preserve '+str(d))
            r=validate(d,j,identity(j,ah));need(r==read(d/'scientific_record.json'),'Scientific record mismatch');key=(j['seed_index'],j['scenario']);need(matched.setdefault(key,r['canonical_sha256'])==r['canonical_sha256'],'Matched demand mismatch')
            for f in d.rglob('*'):
                if f.is_file():
                    with f.open('rb') as h:os.fsync(h.fileno())
            for sub in sorted((f for f in d.rglob('*') if f.is_dir()),key=lambda f:len(f.parts),reverse=True):fsdir(sub)
            durable(d/'controller_receipt.json',receipt(d,j,sha(pp)));dest=root/'commits'/j['id'];need(not dest.exists(),'Duplicate commit');d.rename(dest);fsdir(root/'commits');fsdir(root/'attempts');sizes.append(allocated(dest));print('PASS committed',j['id'],flush=True)
        end,matched=check_prefix(root,plan,ah);need(end==N and len(matched)==384 and len(set(matched.values()))==384,'Confirmatory completeness');startup.check_hashes(w2)
        report={'status':'W4_CONFIRMATORY_COMPLETED','confirmatory_jobs':N,'confirmatory_seeds':128,'matched_workloads':len(matched),'receipt_sha256':{d.name:sha(d/'controller_receipt.json') for d in sorted((root/'commits').iterdir())},'release_sha256':sha(RELEASE),'approval_sha256':ah,'pilot_report_sha256':REPORT_SHA,'pilot_excluded_from_inference':True,'allocated_bytes':sum(sizes),'largest_job_bytes':max(sizes)}
        out=root/'confirmatory_report.json'
        if out.exists():need(read(out)==report,'Existing confirmatory report differs')
        else:durable(out,report)
        print(report['status'],flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--source-root',type=Path,required=True);a.add_argument('--w2-root',type=Path,required=True);a.add_argument('--workspace',type=Path,required=True);a.add_argument('--approval',type=Path,required=True);a.add_argument('--pilot-root',type=Path,required=True);x=a.parse_args();run(x.source_root.resolve(strict=True),x.w2_root.resolve(strict=True),x.workspace.resolve(),x.approval.resolve(),x.pilot_root.resolve(strict=True))
