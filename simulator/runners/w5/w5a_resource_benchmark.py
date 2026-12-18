#!/usr/bin/env python3
"""W5.06: eight explicitly scoped, non-inferential full-workload benchmarks.
No pilot/confirmatory jobs can execute here. Failures are preserved; no retries.
"""
import argparse, copy, csv, fcntl, hashlib, io, itertools, json, math, os, resource, shutil, signal, subprocess, sys, time
from pathlib import Path
import w5a_worker_draft as w
import w5a_controller_validator_draft as v
import w5a_headless_fixture_draft as h
import w5a_integrated_controller_draft as ctl

need=w.need
C3='b36be7686d7d310297e3a21c4d583023a819435ed508739b9190719044d5c236'
CONTROLLER='12c93cb55bedc6ca1db755ce968b63259d7107a6d193617f9a478878f04da54a'
LIMIT=900
BUFFER=128*1024**2

def bench_seed(n):
    return int.from_bytes(hashlib.sha256(f'UGV-W5-RESOURCE-BENCHMARK-V1|{n}'.encode()).digest()[:8],'big') & ((1<<63)-1)

def jobs(c):
    result=[]
    for n,r,(f,p) in itertools.product(w.ROLES,w.REGIMES,(('F0','P0'),('Fplus','Pminus'))):
        j=copy.deepcopy(next(b['job'] for b in c['job_bindings'] if (b['job']['network'],b['job']['regime'],b['job']['fleet_id'],b['job']['port_id'])==(n,r,f,p)))
        j.update(id=f'W5BMARK-{n}-{r}-{f}-{p}',seed=bench_seed(n),seed_index=0,pilot_only=False,benchmark_only=True,excluded_from_inference=True,execution_authorised=False)
        result.append(j)
    need(len(result)==8 and len({j['id'] for j in result})==8 and len({j['seed'] for j in result})==2,'Benchmark design')
    need(not {j['seed'] for j in result}&{b['job']['seed'] for b in c['job_bindings']},'Pilot seed collision')
    return result

def check_seeds(c,candidate):
    old=w.read(candidate/'historical_seed_registry.json'); prior=set()
    def flatten(x):
        if type(x) is int:yield x
        elif isinstance(x,dict):
            for z in x.values():yield from flatten(z)
        elif isinstance(x,list):
            for z in x:yield from flatten(z)
        else:raise RuntimeError('Bad seed registry')
    for x in old.values():prior.update(flatten(x['trial_seeds']));prior.update(flatten(x['replay_seeds']))
    w4=set(flatten(w.read(candidate/'W4_PROTOCOL_DRAFT.json')['seed_pools']))
    need(len(prior)==640 and len(w4)==134 and not prior&w4,'Prior seed registry drift')
    need(not {bench_seed(n) for n in w.ROLES}&(prior|w4|{101}),'Historical/technical seed collision')

def verify(a):
    need(w.sha(Path(ctl.__file__))==CONTROLLER,'Integrated controller drift')
    c,history=ctl.verify_inputs(a)
    need(w.sha(a.c3_summary)==C3,'C3 evidence drift')
    s=w.read(a.c3_summary)
    need(s['status']=='W5_05C3_TECHNICAL_CONTROLLER_PASS_EXECUTION_BLOCKED' and s['technical_commits']==s['resume_revalidated']==4 and s['pilot_simulations_executed']==s['confirmatory_simulations_executed']==0 and s['pilot_execution_authorised'] is False and s['confirmatory_execution_authorised'] is False,'C3 scope')
    return c,history

def worker(a,c,history,j,out):
    start=time.monotonic()
    pf,protocol,baseline=w.check_local(c,a.kit,a.candidate,a.w2,a.um,out)
    check_seeds(c,a.candidate)
    sim,raw,backend,work=w.prepare_runtime(pf,protocol,baseline,a.candidate,a.w2,a.um,out,j['network'])
    # Reuse validated placement configuration, then replace ONLY the seed pool
    # with the separately named benchmark pool before generating any workload.
    template=next(b['job'] for b in c['job_bindings'] if (b['job']['network'],b['job']['regime'],b['job']['fleet_id'],b['job']['port_id'])==(j['network'],j['regime'],j['fleet_id'],j['port_id']))
    homes,ports=w.configure_job(sim,template)
    sim.TRIAL_SEEDS=[j['seed']];sim._make_run_id=lambda:j['id'];sim.THREE_DEPOT_PROVENANCE='W5.06 resource benchmark only'
    def generate():
        od,records=sim.prepare_canonical_trial(j['requests'],demand_seed=sim.derive_trial_seed(j['seed'],'demand'),arrival_seed=sim.derive_trial_seed(j['seed'],'arrival'))
        need(len(od)==len(records)==len(set(od))==j['requests'],'Benchmark OD count')
        need([r.request_id for r in records]==list(range(1,j['requests']+1)),'Request IDs')
        need(all((r.pickup_node,r.dropoff_node)==pair and r.pickup_node!=r.dropoff_node and 0<=r.arrival_time_s<=1800 and r.max_wait_s==480 and sim.nx.has_path(sim.G,r.pickup_node,r.dropoff_node) for r,pair in zip(records,od)),'Benchmark OD validity')
        need(all(x.arrival_time_s<=y.arrival_time_s for x,y in zip(records,records[1:])),'Arrival order')
        return w.encode_trial(sim,records)
    canonical=generate();need(canonical==generate(),'Nonrepeatable benchmark workload')
    digest=w.digest(canonical);need(digest not in {b['canonical_sha256'] for b in c['job_bindings']},'Pilot workload overlap')
    path=out/'canonical_expected.csv';path.write_bytes(canonical)
    identity={'job':j,'contract_sha256':w.CONTRACT,'benchmark_implementation_sha256':w.sha(Path(__file__)),'worker_sha256':h.WORKER,'validator_sha256':h.VALIDATOR,'historical_validator_sha256':h.HIST,'original_app_sha256':w.RAW,'guarded_app_sha256':w.GUARDED,'canonical_sha256':digest,'benchmark_only':True,'pilot_only':False,'pilot_execution_authorised':False,'confirmatory_authorised':False}
    original_settings=sim.build_run_settings
    def settings(*args,**kw):
        s=original_settings(*args,**kw);s['network_validation']=identity;return s
    sim.build_run_settings=settings
    def payload(run_id,fleet,trial,*,run_settings):
        return dict(run_id=run_id,fleet=[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],canonical=w.encode_trial(sim,trial),settings=h.normalized(run_settings))
    ns=dict(vars(sim));ns['prepare_run_output_files']=payload;exec(w.reset_prefix(raw),ns,ns)
    expected=ns['reset_run_state']('greedy',seed=j['seed'],scenario='S4',trial_index=0)
    w.check_payload(expected,{'job':j,'canonical_sha256':digest,'canonical_workload':str(path)},homes,ports,sim,identity)
    w.write(out/'prepared_job.json',{k:val for k,val in expected.items() if k!='canonical'})
    fn=backend.original_functions(raw);methods=backend.extract_methods(raw)
    need(set(fn)=={'run_headless','reset_to_trial','reset_run_state','prepare_run_output_files'} and set(methods)=={'advance','dispatch','step'},'Execution definitions')
    saved={k:getattr(sim,k) for k in fn};saved_methods={k:getattr(sim.SharedRideEngine,k) for k in methods};calls=0
    try:
        compiled={}
        for k,code in fn.items():
            local={};exec(code,vars(sim),local);compiled[k]=local[k]
        def output(run_id,fleet,trial,*,run_settings):
            nonlocal calls
            need(calls==0 and payload(run_id,fleet,trial,run_settings=run_settings)==expected,'Live reset differs from prepared benchmark');calls+=1
            return compiled['prepare_run_output_files'](run_id,fleet,trial,run_settings=run_settings)
        sim.prepare_run_output_files=output
        for k in ('reset_run_state','reset_to_trial'):setattr(sim,k,compiled[k])
        for k,code in methods.items():
            local={};exec(code,vars(sim),local);setattr(sim.SharedRideEngine,k,local[k])
        need(sim.run_headless is saved['run_headless'],'Public headless guard changed')
        status=compiled['run_headless']('S4','greedy',0,max_sim_s=c['max_sim_s'],flush_every=200,record_velocity=False)
        folder=work/'results'/j['id'];need(calls==1 and status['status']=='completed' and Path(status['results_dir']).resolve()==folder.resolve(),'Benchmark did not settle')
        record=h.dual_validate(history,out,folder,j,[j['seed']],expected,identity,c['max_sim_s'],sim=sim)
        need(record==h.dual_validate(history,out,folder,j,[j['seed']],expected,identity,c['max_sim_s']),'Disk validation disagreement')
    finally:
        for k,f in saved.items():setattr(sim,k,f)
        for k,f in saved_methods.items():setattr(sim.SharedRideEngine,k,f)
        sim.build_run_settings=original_settings
    need(backend.verify_guards(sim,raw)==7,'Post-run guards failed');pf.source_check(a.candidate,a.w2,a.um);pf.candidate_files(a.candidate)
    report={'status':'W5_06_BENCHMARK_ARCHIVE_PASS','job':j,'validation':record,'archive_manifest':v.manifest(folder),'headless_wall_s':status['wall_time_s'],'worker_wall_s':time.monotonic()-start,'peak_rss_KiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'pilot_simulations_executed':0,'confirmatory_simulations_executed':0,'pilot_execution_authorised':False,'confirmatory_execution_authorised':False,'guards_restored':True}
    w.write(out/'benchmark_report.json',report)
    print('BENCHMARK PASS',j['id'],flush=True)

def audit(out,j,c,history):
    r=w.read(out/'benchmark_report.json');p=w.read(out/'prepared_job.json');p['canonical']=(out/'canonical_expected.csv').read_bytes();ident=p['settings']['network_validation'];folder=out/'nominal/results'/j['id']
    need(r['status']=='W5_06_BENCHMARK_ARCHIVE_PASS' and r['job']==j and r['guards_restored'] is True and r['pilot_simulations_executed']==r['confirmatory_simulations_executed']==0 and r['pilot_execution_authorised'] is False and r['confirmatory_execution_authorised'] is False,'Benchmark report scope')
    need(ident['job']==j and ident['benchmark_only'] is True and ident['canonical_sha256'] not in {b['canonical_sha256'] for b in c['job_bindings']},'Benchmark identity')
    need(v.manifest(folder)==r['archive_manifest'],'Archive drift')
    need(h.dual_validate(history,out,folder,j,[j['seed']],p,ident,c['max_sim_s'])==r['validation'],'Scientific record drift')
    return r

def bytes_used(path):
    return sum(p.stat().st_blocks*512 for p in [path,*path.rglob('*')] if not p.is_symlink())

def controller(a,c,history):
    root=a.output;need(not root.exists() and root.parent.is_dir() and not any(root.is_relative_to(p) for p in (a.kit,a.candidate,a.w2,a.um)),'Fresh isolated output required')
    need(shutil.disk_usage(root.parent).free>=c['disk_reserve_bytes']+BUFFER,'Disk gate')
    root.mkdir();js=jobs(c);plan={'kind':'W5_06_RESOURCE_BENCHMARK_ONLY','jobs':js,'contract_sha256':w.CONTRACT,'implementation_sha256':w.sha(Path(__file__)),'wall_limit_s':LIMIT,'pilot_authorised':False,'confirmatory_authorised':False}
    v.durable(root/'plan.json',plan);results=[];matched={}
    with (root/'controller.lock').open('xb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for j in js:
            need(shutil.disk_usage(root).free>=c['disk_reserve_bytes']+BUFFER,'Disk gate')
            d=root/j['id'];d.mkdir();v.durable(d/'attempt.json',{'job':j,'plan_sha256':w.sha(root/'plan.json')});out=d/'archive'
            cmd=[sys.executable,'-B',str(Path(__file__).resolve()),'--authorize-benchmark-only','--output',str(root),'--child',j['id']]
            for k in ('contract','historical','dry_report','c2_summary','c3_summary','kit','candidate','w2','um'):cmd.extend(['--'+k.replace('_','-'),str(getattr(a,k))])
            started=time.monotonic();print('START',j['id'],flush=True)
            with (d/'worker.log').open('xb') as log:
                proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,cwd=d,start_new_session=True,pass_fds=(lock.fileno(),),env={**os.environ,'W5_BMARK_PID':str(os.getpid()),'W5_BMARK_FD':str(lock.fileno())})
                try:
                    while proc.poll() is None:
                        need(time.monotonic()-started<LIMIT,'Benchmark timeout; preserve '+str(d))
                        need(shutil.disk_usage(root).free>=c['disk_reserve_bytes']+BUFFER,'Disk threshold reached; preserve '+str(d))
                        time.sleep(.25)
                    need(proc.returncode==0,'Worker failure; inspect '+str(d/'worker.log'))
                except BaseException:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    proc.wait();raise
                finally:log.flush();os.fsync(log.fileno())
            wall=time.monotonic()-started;r=audit(out,j,c,history);core=r['validation']['core'];key=(j['network'],j['regime']);need(matched.setdefault(key,core['canonical_sha256'])==core['canonical_sha256'],'Matched benchmark workload drift')
            res={'job':j,'controller_wall_s':wall,'peak_rss_KiB':r['peak_rss_KiB'],'allocated_bytes':bytes_used(d),'report_sha256':w.sha(out/'benchmark_report.json'),'archive_validated':True,'simulated_duration_s':core['duration_s']}
            v.durable(d/'resource_record.json',res);ctl.sync_tree(d);results.append(res);print('PASS',j['id'],'wall_s',round(wall,3),'RSS_KiB',res['peak_rss_KiB'],'allocated_bytes',res['allocated_bytes'],flush=True)
        need(len(results)==8 and len(matched)==4 and len(set(matched.values()))==4,'Incomplete benchmark')
        for j in js:audit(root/j['id']/'archive',j,c,history)
        free=shutil.disk_usage(root).free;max_wall=max(x['controller_wall_s'] for x in results);max_bytes=max(x['allocated_bytes'] for x in results)
        projected=math.ceil(1.5*max_bytes*144);proposal=max(120,math.ceil(3*max_wall/60)*60)
        report={'status':'W5_06_RESOURCE_BENCHMARK_PASS_PILOT_BLOCKED','benchmarks_completed':8,'distinct_workloads':4,'max_controller_wall_s':max_wall,'max_peak_rss_KiB':max(x['peak_rss_KiB'] for x in results),'max_allocated_bytes_per_job':max_bytes,'suggested_timeout_wall_s':proposal,'conservative_pilot_storage_projection_bytes':projected,'available_bytes':free,'reserve_bytes':c['disk_reserve_bytes'],'pilot_storage_projection_fits':free>=projected+c['disk_reserve_bytes']+BUFFER,'pilot_simulations_executed':0,'confirmatory_simulations_executed':0,'pilot_execution_authorised':False,'confirmatory_execution_authorised':False,'results':results}
        v.durable(root/'benchmark_summary.json',report);print(json.dumps(report,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('contract','historical','dry-report','c2-summary','c3-summary','kit','candidate','w2','um','output'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--authorize-benchmark-only',action='store_true');p.add_argument('--child');a=p.parse_args()
    need(a.authorize_benchmark_only,'Explicit resource benchmark authorisation required')
    for k in ('contract','historical','dry_report','c2_summary','c3_summary','kit','candidate','w2','um','output'):setattr(a,k,getattr(a,k).resolve())
    c,history=verify(a)
    if a.child:
        need(os.environ.get('W5_BMARK_PID')==str(os.getppid()),'Controller-only child');fd=int(os.environ['W5_BMARK_FD']);need(os.fstat(fd).st_ino==(a.output/'controller.lock').stat().st_ino,'Wrong controller lock');fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        js=jobs(c);need(a.child in {j['id'] for j in js},'Not a benchmark job');j=next(j for j in js if j['id']==a.child);d=a.output/j['id'];need(w.read(d/'attempt.json')=={'job':j,'plan_sha256':w.sha(a.output/'plan.json')},'Attempt drift');worker(a,c,history,j,d/'archive')
    else:controller(a,c,history)
if __name__=='__main__':main()
