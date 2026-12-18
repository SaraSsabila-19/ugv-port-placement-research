"""Read-only audit of live pilot evidence; no simulation invocation."""
from confirm_contract import *
import argparse,fcntl,shutil,os,platform,importlib.metadata as md
import pilot_controller as old

def audit(source,w2,root,require_full_capacity=True):
    r=pilot_report();need(root==(Path.home()/'Downloads'/pc.verify_release()['workspace_name']).resolve() and root.is_dir(),'Wrong pilot workspace');need(sha(root/'pilot_report.json')==REPORT_SHA,'Live pilot report drift')
    need((root/'controller.lock').is_file() and not (root/'controller.lock').is_symlink(),'Missing pilot lock')
    with (root/'controller.lock').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        need(not list((root/'attempts').iterdir()),'Unresolved pilot attempt')
        pp=root/'plan.json';plan={'release_sha256':r['release_sha256'],'approval_sha256':r['approval_sha256'],'jobs':pc.verify_release()['jobs'],'source_root':str(source),'w2_root':str(w2),'pilot_only':True};need(read(pp)==plan and not pp.is_symlink(),'Pilot plan drift')
        dirs=sorted((root/'commits').iterdir());need({d.name:sha(d/'controller_receipt.json') for d in dirs}==r['receipt_sha256'],'Pilot receipt hash mismatch')
        n,matched=old.check_prefix(root,plan,r['approval_sha256']);need(n==96 and len(matched)==12 and len(set(matched.values()))==12,'Pilot completeness')
        hashes=sum(len(read(d/'controller_receipt.json')['files']) for d in dirs)
        sizes=[sum(f.stat().st_blocks*512 for f in d.rglob('*') if f.is_file()) for d in dirs]
        need(sum(sizes)==r['pilot_allocated_bytes'] and max(sizes)==r['largest_job_bytes'],'Pilot allocation drift (investigate filesystem change)')
        # Exact source/package and historical runner environment, but no worker calls.
        from production_worker import startup
        p,b,*_=startup.static(source,w2);need(platform.python_version()=='3.14.4' and sys.executable==p['environment']['executable'],'Python version/path')
        norm=lambda n:re.sub(r'[-_.]+','-',n).lower();expected={norm(n):v for n,v in (line.split('==',1) for line in (HERE/'preflight/historical/requirements-freeze.txt').read_text().splitlines() if line.strip())};actual={norm(d.metadata['Name']):d.version for d in md.distributions()};need(actual==expected and len(actual)==43,'Environment mismatch')
        free=shutil.disk_usage(root).free;required=RESERVE+math.ceil(max(sizes)*N*1.25);need(free>=RESERVE and (not require_full_capacity or free>=required),'Conservative confirmatory disk gate')
        need(sha(root/'pilot_report.json')==REPORT_SHA and {d.name:sha(d/'controller_receipt.json') for d in dirs}==r['receipt_sha256'],'Pilot evidence changed during audit')
        return {'status':'PILOT_RAW_ARCHIVES_REVALIDATED_CONFIRMATORY_BLOCKED','pilot_report_sha256':REPORT_SHA,'confirm_release_sha256':sha(RELEASE),'pilot_jobs_revalidated':n,'pilot_file_hashes_rechecked':hashes,'matched_workloads':len(matched),'distinct_workloads':len(set(matched.values())),'source_fingerprints':len(p['fingerprints']),'original_um_inputs':len(b['original_source']),'packages_verified':len(actual),'allocated_bytes':sum(sizes),'largest_job_bytes':max(sizes),'free_bytes':free,'required_bytes_conservative':required,'confirmatory_jobs_proposed':N,'pilot_simulations_executed':0,'confirmatory_simulations_executed':0,'pilot_outcomes_exported':False}

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--source-root',type=Path,required=True);a.add_argument('--w2-root',type=Path,required=True);a.add_argument('--pilot-root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);x=a.parse_args();verify_release();s,w,r=[v.resolve(strict=True) for v in (x.source_root,x.w2_root,x.pilot_root)];o=x.output.resolve();need(not any(o.is_relative_to(v) for v in (s,w,r,HERE)),'Unsafe audit output');result=audit(s,w,r);write(o,result);print(json.dumps(result,indent=2))
