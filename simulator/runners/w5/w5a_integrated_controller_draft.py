#!/usr/bin/env python3
"""W5.05C3: isolated serial controller, real technical archives, pilot worker draft.
Only the four fixed technical fixtures can execute through this CLI.
Pilot and confirmatory execution are unconditionally blocked in this draft.
"""
import argparse, copy, fcntl, json, math, os, shutil, signal, subprocess, sys, time, uuid
from pathlib import Path
import w5a_worker_draft as w
import w5a_controller_validator_draft as v
import w5a_headless_fixture_draft as h

need=w.need
C2='baf660f72483f32ea8f85705217571dae88895dd2a1969b2c679caa90aeeef56'
HARNESS='b7d26ec672232f0914dc6401ead6debb854fd07d78dac5082255cce2d4b38b57'
CASES=[{'id':f'W5C2-TECH-{n}-SOC{int(s*100)}','network':n,'soc':s} for n in ('UTP','UM') for s in (.25,.75)]
TIMEOUT=300

def blocked(*args,**kw):
    raise RuntimeError('Pilot/confirmatory execution blocked: representative benchmark and separate reviewed release required')

def fsdir(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def sync_tree(p):
    for x in sorted(p.rglob('*'),reverse=True):
        need(not x.is_symlink() and (x.is_file() or x.is_dir()),'Nonregular attempt member')
        if x.is_file():
            with x.open('rb') as f:os.fsync(f.fileno())
        else:fsdir(x)
    fsdir(p)

def verify_inputs(a):
    need(sys.dont_write_bytecode and not sys.flags.optimize,'Use -B without -O')
    for module,digest in ((w,h.WORKER),(v,h.VALIDATOR),(h,HARNESS)):
        need(w.sha(Path(module.__file__))==digest,'Implementation drift: '+module.__name__)
    c=w.read_contract(a.contract);history=h.historical_bytes(a.historical)
    need(w.sha(a.dry_report)==h.DRY,'C1 report drift')
    need(w.sha(a.c2_summary)==C2,'C2 summary drift')
    r=w.read(a.c2_summary)
    need(r['status']=='W5_05C2_PASS_PILOT_EXECUTION_BLOCKED' and r['technical_headless_fixtures_passed']==4 and r['historical_validator_agreement'] is True and r['pilot_simulations_executed']==r['confirmatory_simulations_executed']==0 and r['pilot_execution_authorised'] is False,'C2 scope')
    return c,history

def plan(a):
    return {'kind':'W5_C3_TECHNICAL_CONTROLLER_ONLY','cases':CASES,'contract_sha256':w.CONTRACT,'controller_sha256':w.sha(Path(__file__)),'worker_sha256':h.WORKER,'validator_sha256':h.VALIDATOR,'harness_sha256':HARNESS,'historical_sha256':h.HIST,'c2_summary_sha256':C2,'wall_timeout_s':TIMEOUT,'pilot_authorised':False,'confirmatory_authorised':False,'paths':{k:str(getattr(a,k).resolve()) for k in ('contract','historical','dry_report','c2_summary','kit','candidate','w2','um')}}

def receipt(d,job,ph):
    return {'kind':'W5_C3_TECHNICAL_COMPLETION','case':job,'plan_sha256':ph,'pilot_completion':False,'confirmatory_completion':False,'files':v.manifest(d)}

def verify_archive(d,case,c,history):
    out=d/'fixture';r=w.read(out/'headless_fixture_report.json');j0=next(b['job'] for b in c['job_bindings'] if b['job']['network']==case['network'] and b['job']['soc']==case['soc'] and b['job']['fleet_id']==('F0' if case['soc']==.25 else 'Fplus') and b['job']['port_id']==('P0' if case['soc']==.25 else 'Pminus'))
    j={**j0,'id':case['id'],'requests':1,'seed':101,'seed_index':0,'pilot_only':False,'technical_fixture_only':True}
    need(r['status']=='W5_05C2_FIXED_HEADLESS_FIXTURE_PASS' and r['fixture_id']==case['id'] and r['network']==case['network'] and r['soc']==case['soc'] and r['fixture_only'] is True and r['seed']==101 and r['fixed_od']==list(h.OD[case['network']]) and r['manual_requests']==r['completed_requests']==1 and r['max_sim_s']==h.MAX_SIM and r['guards_restored'] is True and r['execution_authorised'] is False and r['pilot_simulations_executed']==r['confirmatory_simulations_executed']==0,'Technical fixture scope')
    p=w.read(out/'prepared_fixture.json');p['canonical']=(out/'canonical_expected.csv').read_bytes();identity=p['settings']['network_validation'];expected_identity={'job':j,'contract_sha256':w.CONTRACT,'fixture_harness_sha256':HARNESS,'worker_sha256':h.WORKER,'terminal_validator_sha256':h.VALIDATOR,'historical_validator_sha256':h.HIST,'original_app_sha256':w.RAW,'guarded_app_sha256':w.GUARDED,'canonical_sha256':w.digest(p['canonical']),'technical_fixture_only':True,'pilot_only':False,'pilot_execution_authorised':False,'confirmatory_authorised':False}
    need(identity==expected_identity,'Fixture identity drift');need(p['run_id']==j['id'],'Prepared run ID')
    folder=out/'nominal/results'/j['id'];need(v.manifest(folder)==r['archive_manifest'],'Fixture archive drift')
    need(w.digest(p['canonical']) not in {b['canonical_sha256'] for b in c['job_bindings']},'Pilot workload overlap')
    actual=h.dual_validate(history,out,folder,j,[101],p,identity,h.MAX_SIM)
    need(actual==r['validation'] and actual['core']['completed_requests']==1,'Disk scientific record drift')
    return {'case':case,'validation':actual,'fixture_report_sha256':w.sha(out/'headless_fixture_report.json')}

def prefix(root,p,c,history):
    need(not list((root/'attempts').iterdir()),'Unresolved attempt; stop for manual audit')
    dirs=list((root/'commits').iterdir());need(len(dirs)<=len(CASES),'Too many commits')
    need({d.name for d in dirs}=={case['id'] for case in CASES[:len(dirs)]},'Noncontiguous prefix')
    ph=w.sha(root/'plan.json')
    for case in CASES[:len(dirs)]:
        d=root/'commits'/case['id']
        need(d.name==case['id'] and d.is_dir() and not d.is_symlink(),'Noncontiguous prefix')
        need(w.read(d/'controller_receipt.json')==receipt(d,case,ph),'Committed bytes changed')
        need(verify_archive(d,case,c,history)==w.read(d/'scientific_record.json'),'Committed scientific record changed')
    return len(dirs)

def launch(cmd,d,limit):
    started=time.monotonic()
    with (d/'worker.log').open('xb') as log:
        proc=subprocess.Popen(cmd,cwd=d,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:rc=proc.wait(timeout=limit)
        except BaseException:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait();raise
        finally:log.flush();os.fsync(log.fileno())
    need(rc==0,'Worker failed; preserve '+str(d))
    return time.monotonic()-started

def run_controller(a,c,history):
    need(not a.output.is_symlink(),'Symlink output root');root=a.output.resolve();need(root.parent.is_dir() and not any(root.is_relative_to(getattr(a,k).resolve()) for k in ('kit','candidate','w2','um')),'Unsafe output root')
    need(shutil.disk_usage(root.parent).free>=c['disk_reserve_bytes']+128*1024**2,'Disk gate')
    root.mkdir(exist_ok=True);need(not root.is_symlink(),'Symlink root')
    with (root/'controller.lock').open('a+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for name in ('attempts','commits'):
            q=root/name;q.mkdir(exist_ok=True);need(q.is_dir() and not q.is_symlink(),'Unsafe controller directory')
        p=plan(a);pp=root/'plan.json'
        if not pp.exists():
            need(not list((root/'attempts').iterdir()) and not list((root/'commits').iterdir()),'Missing plan in nonempty workspace');v.durable(pp,p)
        need(w.read(pp)==p,'Plan drift');start=prefix(root,p,c,history)
        for case in CASES[start:]:
            need(shutil.disk_usage(root).free>=c['disk_reserve_bytes']+128*1024**2,'Disk reserve reached')
            d=root/'attempts'/(case['id']+'-'+uuid.uuid4().hex);d.mkdir();fsdir(d.parent)
            v.durable(d/'attempt.json',{'case':case,'plan_sha256':w.sha(pp),'technical_only':True})
            cmd=[sys.executable,'-B',str(Path(h.__file__).resolve()),'--contract',p['paths']['contract'],'--historical',p['paths']['historical'],'--dry-report',p['paths']['dry_report'],'--kit',p['paths']['kit'],'--candidate',p['paths']['candidate'],'--w2',p['paths']['w2'],'--um',p['paths']['um'],'--network',case['network'],'--soc',str(case['soc']),'--output',str(d/'fixture')]
            wall=launch(cmd,d,TIMEOUT)
            record=verify_archive(d,case,c,history);v.durable(d/'scientific_record.json',record);v.durable(d/'resource_record.json',{'wall_time_s':wall,'technical_only':True})
            v.durable(d/'controller_receipt.json',receipt(d,case,w.sha(pp)));sync_tree(d)
            dest=root/'commits'/case['id'];need(not dest.exists(),'Commit exists');d.rename(dest);fsdir(dest.parent);fsdir(d.parent)
            print('COMMITTED TECHNICAL FIXTURE',case['id'],flush=True)
        need(prefix(root,p,c,history)==4,'Incomplete commit prefix')
        # Deliberately leave an unresolved empty attempt in this isolated test workspace,
        # then ensure the same controller cannot resume until it is removed.
        probe=root/'attempts'/'negative-control';probe.mkdir()
        try:need(v.rejected(lambda:prefix(root,p,c,history),'unresolved_attempt')=='unresolved_attempt','Unresolved attempt control')
        finally:probe.rmdir();fsdir(probe.parent)
        need(prefix(root,p,c,history)==4,'Resume failed')
        report={'status':'W5_05C3_TECHNICAL_CONTROLLER_PASS_EXECUTION_BLOCKED','technical_commits':4,'resume_revalidated':4,'unresolved_attempt_rejected':True,'pilot_simulations_executed':0,'confirmatory_simulations_executed':0,'pilot_execution_authorised':False,'confirmatory_execution_authorised':False,'plan_sha256':w.sha(pp),'receipt_sha256':{case['id']:w.sha(root/'commits'/case['id']/'controller_receipt.json') for case in CASES}}
        rp=root/'controller_integration_report.json'
        if rp.exists():need(w.read(rp)==report,'Report drift')
        else:v.durable(rp,report)
        print(json.dumps(report,indent=2),flush=True)

# Full workload implementation draft. The unconditional gate is intentional;
# the next reviewed release must implement benchmark/approval binding before
# this function can reach the live reset. No CLI exposes this path.
def pilot_worker_draft(a,c,binding,history,out):
    blocked()
    j=binding['job'];need(binding in c['job_bindings'],'Foreign job')
    pf,protocol,baseline=w.check_local(c,a.kit,a.candidate,a.w2,a.um,out)
    sim,raw,backend,work=w.prepare_runtime(pf,protocol,baseline,a.candidate,a.w2,a.um,out,j['network'])
    payload,identity=w.prepare_job(sim,w.reset_prefix(raw),binding,w.CONTRACT,h.WORKER)
    identity={**identity,'integrated_worker_sha256':w.sha(Path(__file__)),'terminal_validator_sha256':h.VALIDATOR,'historical_validator_sha256':h.HIST}
    payload['settings']['network_validation']=identity
    expected=h.normalized({k:val for k,val in payload.items() if k!='canonical'});expected['canonical']=payload['canonical']
    (out/'canonical_expected.csv').write_bytes(expected['canonical']);w.write(out/'prepared_job.json',{k:val for k,val in expected.items() if k!='canonical'})
    orig_settings=sim.build_run_settings
    def settings(*args,**kw):
        s=orig_settings(*args,**kw);s['network_validation']=identity;return s
    sim.build_run_settings=settings
    fn=backend.original_functions(raw);methods=backend.extract_methods(raw)
    need(set(fn)=={'run_headless','reset_to_trial','reset_run_state','prepare_run_output_files'} and set(methods)=={'advance','dispatch','step'},'Execution definition set')
    saved={k:getattr(sim,k) for k in fn};saved_methods={k:getattr(sim.SharedRideEngine,k) for k in methods};calls=0
    try:
        compiled={}
        for k,code in fn.items():
            local={};exec(code,vars(sim),local);compiled[k]=local[k]
        def output(run_id,fleet,trial,*,run_settings):
            nonlocal calls
            actual={'run_id':run_id,'fleet':[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],'settings':h.normalized(run_settings),'canonical':w.encode_trial(sim,trial)}
            need(calls==0 and actual==expected,'Live reset differs from verified preparation');calls+=1
            return compiled['prepare_run_output_files'](run_id,fleet,trial,run_settings=run_settings)
        sim.prepare_run_output_files=output
        for k in ('reset_run_state','reset_to_trial'):setattr(sim,k,compiled[k])
        for k,code in methods.items():
            local={};exec(code,vars(sim),local);setattr(sim.SharedRideEngine,k,local[k])
        need(sim.run_headless is saved['run_headless'],'Public headless guard changed')
        status=compiled['run_headless']('S4',j['algorithm'],j['seed_index'],max_sim_s=c['max_sim_s'],flush_every=200,record_velocity=False)
        folder=work/'results'/j['id'];need(calls==1 and status['status']=='completed' and Path(status['results_dir']).resolve()==folder.resolve(),'Incomplete pilot archive')
        record=h.dual_validate(history,out,folder,j,[w.seed(j['network'],i) for i in range(4)],expected,identity,c['max_sim_s'],sim=sim)
        need(record==h.dual_validate(history,out,folder,j,[w.seed(j['network'],i) for i in range(4)],expected,identity,c['max_sim_s']),'Disk validation disagreement')
    finally:
        for k,f in saved.items():setattr(sim,k,f)
        for k,f in saved_methods.items():setattr(sim.SharedRideEngine,k,f)
        sim.build_run_settings=orig_settings
    need(backend.verify_guards(sim,raw)==7,'Post-run guards failed');pf.source_check(a.candidate,a.w2,a.um);pf.candidate_files(a.candidate)
    w.write(out/'scientific_record.json',record)
    return record

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('contract','historical','dry-report','c2-summary','kit','candidate','w2','um','output'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--pilot',action='store_true');a=p.parse_args()
    if a.pilot:blocked()
    for k in ('contract','historical','dry_report','c2_summary','kit','candidate','w2','um','output'):setattr(a,k,getattr(a,k).resolve())
    c,history=verify_inputs(a)
    need(v.rejected(lambda:pilot_worker_draft(None,None,None,None,None),'pilot_blocked')=='pilot_blocked','Pilot gate')
    run_controller(a,c,history)
if __name__=='__main__':main()
