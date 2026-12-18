#!/usr/bin/env python3
"""Isolated repeat of W5.06 benchmarks, comparing 1/4/5/6 workers.
Never launches W5A or confirmatory jobs. Preserves all inputs and attempts.
"""
import argparse, fcntl, hashlib, json, math, os, shutil, signal, subprocess, sys, time, zipfile
from pathlib import Path
import w5a_resource_benchmark as b
import w5a_worker_draft as w
import w5a_controller_validator_draft as v

need=w.need
BENCH='a45a3b680b8361994b1ed45b2a96a5df2ceac3832af0b088810d8d4092fc3c91'
PILOT='be043d776d647964ae14f3be729e2496dd0fc04a10858212bebf9cecb2d50a9f'
RELEASE='d0fa2d72bc0aef24ae95026287ff68842fffae2f745a5b5fe2f136ad8e7f9be9'
ACCEPT='db54a677c55066c8243df1b39d601f13565874f1242a89df1699c96fa755b090'
KEYS=('contract','historical','dry_report','c2_summary','c3_summary','kit','candidate','w2','um')
LIMIT=900
GIB=1024**3
ENV={k:'1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS')}

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024**2),b''):h.update(chunk)
    return h.hexdigest()

def memory():
    vals={}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key,val=line.split(':',1)
        if key in ('MemAvailable','SwapTotal','SwapFree'):vals[key]=int(val.split()[0])*1024
    return vals['MemAvailable'],vals['SwapTotal']-vals['SwapFree']

def compression(folder,output):
    files=sorted(p for p in folder.rglob('*') if p.is_file())
    need(all(not p.is_symlink() for p in files),'Symlink in benchmark directory')
    expected={p.relative_to(folder).as_posix():sha(p) for p in files}
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in files:z.write(p,p.relative_to(folder).as_posix())
    with zipfile.ZipFile(output) as z:
        need(z.testzip() is None and len(z.namelist())==len(expected) and set(z.namelist())==set(expected),'ZIP member or CRC mismatch')
        for n,h in expected.items():need(hashlib.sha256(z.read(n)).hexdigest()==h,'Compression round-trip mismatch: '+n)
    return output.stat().st_size

def batch(a,c,history,n,reference):
    root=a.output/f'workers_{n}';root.mkdir()
    js=b.jobs(c)
    # Longest expected workload first; same ordering for all configurations.
    js.sort(key=lambda j:(j['network']!='UM',j['regime']!='high_soc_demand',j['id']))
    plan={'kind':'W5_06_RESOURCE_BENCHMARK_ONLY','jobs':js,'contract_sha256':w.CONTRACT,'implementation_sha256':BENCH,'wall_limit_s':LIMIT,'pilot_authorised':False,'confirmatory_authorised':False}
    v.durable(root/'plan.json',plan);ph=sha(root/'plan.json')
    pending=list(js);active={};results=[];start=time.monotonic();min_mem=memory()[0];max_swap=memory()[1];max_active=0
    print(f'===== WORKERS {n}: 8 TECHNICAL JOBS =====',flush=True)
    with (root/'controller.lock').open('xb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            while pending or active:
                mem,swap=memory();min_mem=min(min_mem,mem);max_swap=max(max_swap,swap)
                need(mem>=768*1024**2,'Low available memory; stop and preserve batch')
                need(shutil.disk_usage(root).free>=c['disk_reserve_bytes']+b.BUFFER,'Disk gate')
                while pending and len(active)<n:
                    j=pending.pop(0);d=root/j['id'];d.mkdir();v.durable(d/'attempt.json',{'job':j,'plan_sha256':ph})
                    cmd=[sys.executable,'-B',str(Path(b.__file__).resolve()),'--authorize-benchmark-only','--output',str(root),'--child',j['id']]
                    for k in KEYS:cmd.extend(['--'+k.replace('_','-'),str(getattr(a,k))])
                    log=(d/'worker.log').open('xb')
                    try:
                        proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,cwd=d,start_new_session=True,pass_fds=(lock.fileno(),),env={**os.environ,**ENV,'W5_BMARK_PID':str(os.getpid()),'W5_BMARK_FD':str(lock.fileno())})
                    except BaseException:log.close();raise
                    active[j['id']]=(proc,log,time.monotonic(),j,d);max_active=max(max_active,len(active));print('START',n,j['id'],flush=True)
                for jid,(proc,log,t,j,d) in list(active.items()):
                    if proc.poll() is None:
                        need(time.monotonic()-t<LIMIT,'Timeout: '+str(d));continue
                    log.flush();os.fsync(log.fileno());log.close()
                    active.pop(jid)
                    need(proc.returncode==0,'Worker failure: '+str(d/'worker.log'))
                    wall=time.monotonic()-t
                    r=b.audit(d/'archive',j,c,history)
                    core=r['validation']['core'];folder=d/'archive'/'nominal'/'results'/jid
                    # Compare deterministic scientific artifacts, not timing or location metadata.
                    files={k:sha(folder/k) for k in ('canonical_requests.csv','request_results.csv','vehicle_results.csv','assignment_events.csv','charging_events.csv','leg_execution_events.csv','passenger_events.csv')}
                    scientific={'core':core,'files':files}
                    need(reference.setdefault(jid,scientific)==scientific,'Concurrency changed deterministic scientific results: '+jid)
                    row={'job':j,'controller_observed_wall_s':wall,'worker_wall_s':r['worker_wall_s'],'peak_rss_KiB':r['peak_rss_KiB'],'allocated_bytes':b.bytes_used(d),'canonical_sha256':core['canonical_sha256'],'archive_validated':True,'scientific_file_sha256':files}
                    v.durable(d/'parallel_record.json',row);results.append(row);print('PASS',n,jid,round(wall,2),flush=True)
                if active:time.sleep(.15)
        finally:
            for proc,log,t,j,d in active.values():
                if proc.poll() is None:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                proc.wait();log.close()
    elapsed=time.monotonic()-start
    need(len(results)==8 and len(reference)==8 and max_active==n,'Incomplete parallel coverage')
    matched={}
    for row in results:
        j=row['job'];k=(j['network'],j['regime']);need(matched.setdefault(k,row['canonical_sha256'])==row['canonical_sha256'],'Matched workload drift')
    need(len(set(matched.values()))==4,'Workload coverage')
    report={'workers':n,'jobs':8,'elapsed_s':elapsed,'jobs_per_hour':8*3600/elapsed,'min_guest_available_bytes':min_mem,'max_guest_swap_used_bytes':max_swap,'max_active_workers':max_active,'max_individual_rss_KiB':max(r['peak_rss_KiB'] for r in results),'max_observed_job_wall_s':max(r['controller_observed_wall_s'] for r in results),'results':sorted(results,key=lambda r:r['job']['id'])}
    v.durable(root/'batch_summary.json',report);print('BATCH PASS',n,'seconds',round(elapsed,2),'jobs/hour',round(report['jobs_per_hour'],2),flush=True)
    return report

def evidence(a,summary):
    dest=a.output/'READINESS_EVIDENCE.zip'
    paths={ 'parallel_summary.json':summary,
        'w2/protocol.json':a.w2/'protocol.json',
        'w2/nominal/app.py':a.w2/'nominal/app.py',
        'w2/nominal/flexible_depot_policy.py':a.w2/'nominal/flexible_depot_policy.py',
        'w2/nominal/charging_port_allocator.py':a.w2/'nominal/charging_port_allocator.py',
        'w2/runner.py':a.w2/'runner.py',
        'w2/energy_model.py':a.w2/'energy_model.py',
        'candidate/W4_PROTOCOL_DRAFT.json':a.candidate/'W4_PROTOCOL_DRAFT.json',
        'candidate/historical_seed_registry.json':a.candidate/'historical_seed_registry.json',
        'candidate/SHA256SUMS.txt':a.candidate/'SHA256SUMS.txt',
        'candidate/technical/R18_9_isolated_integration_v1/baseline/BASELINE.json':a.candidate/'technical/R18_9_isolated_integration_v1/baseline/BASELINE.json',
        'pilot/W5A_ACCEPTANCE_REPORT.json':a.pilot_release.parent/'pilot_campaign/W5A_ACCEPTANCE_REPORT.json'}
    for p in a.candidate.glob('*.py'):paths['candidate/'+p.name]=p
    # A bounded file inventory, not a copy of thousands of historical outputs.
    dirs=[];tables=[];repo=a.w2.parent.parent
    for base,children,files in os.walk(repo/'revisions',followlinks=False):
        rel=Path(base).relative_to(repo);depth=len(rel.parts)
        if depth<=2:dirs.append(str(rel))
        children[:]=sorted(d for d in children if d not in {'results','commits','attempts','.git','__pycache__'} and not (Path(base)/d).is_symlink()) if depth<5 else []
        for name in sorted(files):
            low=name.lower()
            if low.endswith(('.csv','.json','.md','.parquet')) and any(k in low for k in ('contrast','aggregate','summary','effect','analysis','protocol','seed','manifest','variance','precision','metric','result')):
                p=Path(base)/name
                if p.is_file() and not p.is_symlink():tables.append({'path':str(p.relative_to(repo)),'bytes':p.stat().st_size})
    inventory=a.output/'historical_evidence_inventory.json';v.durable(inventory,{'repo':str(repo),'revision_directories':sorted(dirs),'candidate_analysis_files':tables,'scope':'bounded scan; per-run results directories excluded'})
    paths[inventory.name]=inventory
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,path in sorted(paths.items()):
            need(path.is_file() and not path.is_symlink(),'Evidence input missing: '+str(path));z.write(path,name)
    with zipfile.ZipFile(dest) as z:
        need(z.testzip() is None and set(z.namelist())==set(paths),'Evidence ZIP failure')
        for name,path in paths.items():need(hashlib.sha256(z.read(name)).hexdigest()==sha(path),'Evidence ZIP hash mismatch')
    print('EVIDENCE ZIP:',dest,'SHA256:',sha(dest),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in (*KEYS,'output','pilot_zip','pilot_release'):p.add_argument('--'+k.replace('_','-'),required=True,type=Path)
    p.add_argument('--technical-only',action='store_true');a=p.parse_args();need(a.technical_only,'Explicit technical-only scope required')
    for k in (*KEYS,'output','pilot_zip','pilot_release'):setattr(a,k,getattr(a,k).resolve())
    need(sha(Path(b.__file__))==BENCH,'Benchmark source drift');c,history=b.verify(a);b.check_seeds(c,a.candidate)
    need(sha(a.pilot_zip)==PILOT and sha(a.pilot_release)==RELEASE,'Pilot evidence drift')
    acc=a.pilot_release.parent/'pilot_campaign/W5A_ACCEPTANCE_REPORT.json';need(sha(acc)==ACCEPT,'Pilot acceptance drift')
    need(len(os.sched_getaffinity(0))>=6,'Six available vCPUs required')
    need(not a.output.exists() and a.output.parent.is_dir() and not any(a.output.is_relative_to(x) for x in (a.kit,a.candidate,a.w2,a.um,a.pilot_release.parent)),'Fresh isolated output required')
    need(shutil.disk_usage(a.output.parent).free>=c['disk_reserve_bytes']+b.BUFFER+GIB,'Insufficient benchmark storage')
    a.output.mkdir();reference={};reports=[]
    for n in (1,4,5,6):reports.append(batch(a,c,history,n,reference))
    # Compress the eight serial benchmark directories, retaining originals.
    zdir=a.output/'compression_test';zdir.mkdir();sizes=[]
    for j in b.jobs(c):sizes.append(compression(a.output/'workers_1'/j['id'],zdir/(j['id']+'.zip')))
    # Near-ties choose lower concurrency; this is preliminary engineering evidence.
    peak=max(r['jobs_per_hour'] for r in reports);recommended=min(r['workers'] for r in reports if r['workers']>1 and r['jobs_per_hour']>=.95*peak) if any(r['workers']>1 and r['jobs_per_hour']>=.95*peak for r in reports) else 1
    best=next(r for r in reports if r['workers']==recommended)
    storage=math.ceil(1.5*max(sizes)*7248);free=shutil.disk_usage(a.output).free
    report={'status':'W5_PARALLEL_READINESS_TECHNICAL_PASS_CONFIRMATORY_BLOCKED','technical_jobs':32,'unique_technical_jobs':8,'scientific_replay_agreement':32,'worker_configurations':[1,4,5,6],'recommended_workers_provisional':recommended,'serial_speedup':best['jobs_per_hour']/reports[0]['jobs_per_hour'],'compression_round_trip_passed':8,'max_compressed_job_bytes':max(sizes),'projected_compressed_bytes_7248':storage,'available_bytes':free,'disk_reserve_bytes':c['disk_reserve_bytes'],'compression_projection_fits':free>=storage+c['disk_reserve_bytes']+b.BUFFER,'illustrative_7248_hours':7248/best['jobs_per_hour'],'pilot_jobs_rerun':0,'confirmatory_jobs_executed':0,'confirmatory_execution_authorised':False,'thread_limits':ENV,'batches':reports}
    path=a.output/'parallel_summary.json';v.durable(path,report);evidence(a,path)
    print(json.dumps({k:v for k,v in report.items() if k!='batches'},indent=2),flush=True)
    for r in reports:print('WORKERS',r['workers'],'ELAPSED_S',round(r['elapsed_s'],2),'JOBS_PER_HOUR',round(r['jobs_per_hour'],2),'MIN_AVAILABLE_GIB',round(r['min_guest_available_bytes']/GIB,3),'MAX_SWAP_MIB',round(r['max_guest_swap_used_bytes']/1024**2,3),flush=True)

if __name__=='__main__':main()
