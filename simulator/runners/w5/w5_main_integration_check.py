#!/usr/bin/env python3
"""Bounded W5B–E integration tests, not an experimental campaign runner.
Only the fixed technical matrix below is executable. No confirmatory seed is used.
"""
import argparse, collections, fcntl, hashlib, logging, os, resource, shutil, signal, subprocess, sys, time
from pathlib import Path
import w5a_worker_draft as w
import w5a_controller_validator_draft as v
import w5a_headless_fixture_draft as h
import w5a_resource_benchmark as b
import w5_parallel_readiness as parallel
import w5e_queue_pressure_draft as q
need=w.need
DESIGN='96ddad7739888b9093244371143839a2b67475635ea6acecd34bcf6b4e017ad6'
POLICY='ccd097b12ca57c58b6d863390ee93d1ee8172b76d61c1fa9060df0b095818ad8'
PROTOCOL='cfab18bd8cc2b08e7bfb525e7369191e7c277609b5e5de06fe281741e20b2558'
PARALLEL='d2ea4dc45abc249dceffc4d38e384f10b96179247dd93a99d825148c0f9f517c'
BENCH=parallel.BENCH
SUMMARY='9856958774a423dfd671e418de6d744168f6cca2aae7f0bc0fb8cc098ca2eea6'
MAX_SIM=14400
LIMIT=900
WORKERS=5
ARGS=(*parallel.KEYS,'design','protocol','readiness_summary')
# Match policies on identical inputs; exercise all factor levels without using any main job.
CASES=(('nominal','greedy',150,.25,'F0','P0','baseline_time'),
       ('nominal','greedy',150,.25,'F0','P0','queue_pressure_draft'),
       ('academic','greedy',150,.25,'Fplus','Pplus','baseline_time'),
       ('academic','greedy',150,.25,'Fplus','Pplus','queue_pressure_draft'),
       ('hostel','hungarian',150,.25,'Fminus','Pminus','baseline_time'),
       ('academic','greedy',100,.25,'Fplus','P0','baseline_time'),
       ('academic','greedy',100,.5,'Fplus','P0','baseline_time'),
       ('academic','hungarian',200,.75,'Fminus','Pplus','baseline_time'))

def seed(n):return int.from_bytes(hashlib.sha256(f'UGV-W5-MAIN-INTEGRATION-TECH-V1|{n}'.encode()).digest()[:8],'big') & ((1<<63)-1)
def jobs():
    result=[]
    for n in w.ROLES:
        for i,(s,algo,count,soc,f,p,policy) in enumerate(CASES):
            result.append(dict(id=f'W5TECH-{n}-{i:02d}',network=n,scenario=s,algorithm=algo,requests=count,soc=soc,fleet_id=f,port_id=p,fleet=w.FLEETS[f],ports=w.PORTS[p],roles=w.ROLES[n],model='E0',policy=policy,seed=seed(n),seed_index=0,technical_only=True,excluded_from_inference=True,execution_authorised=False))
    return result

def check_design(d,c,candidate):
    need(d['status']=='DRAFT_NOT_APPROVED_NOT_EXECUTABLE' and d['confirmatory_execution_authorised'] is False and d['sample_size_provisional'] is True,'Draft scope')
    js=d['jobs'];need(len(js)==len({j['id'] for j in js})==7248 and collections.Counter(j['stage'] for j in js)=={'W5B':3456,'W5CD':3024,'W5E':768},'Draft counts')
    pools={s for x in d['seed_pools'].values() for s in x};need(len(pools)==154 and pools=={j['seed'] for j in js},'Draft seed pools')
    need(all(j['execution_authorised'] is False for j in js),'Draft execution flag')
    old=w.read(candidate/'historical_seed_registry.json')
    def flat(x):
        if type(x) is int:yield x
        elif isinstance(x,dict):
            for y in x.values():yield from flat(y)
        elif isinstance(x,list):
            for y in x:yield from flat(y)
        else:raise RuntimeError('Invalid seed record')
    historical={s for x in old.values() for k in ('trial_seeds','replay_seeds') for s in flat(x[k])}
    w4=set(flat(w.read(candidate/'W4_PROTOCOL_DRAFT.json')['seed_pools']))
    prior=historical|w4|{x['job']['seed'] for x in c['job_bindings']}|{b.bench_seed(n) for n in w.ROLES}|{101}
    technical={seed(n) for n in w.ROLES}
    need(len(historical)==640 and len(w4)==134 and not historical&w4 and not pools&prior and len(technical)==2 and not technical&(pools|prior),'Seed overlap')
    return d

def verify(a):
    for p,digest in ((a.design,DESIGN),(a.protocol,PROTOCOL),(a.readiness_summary,SUMMARY),(Path(q.__file__),POLICY),(Path(parallel.__file__),PARALLEL),(Path(b.__file__),BENCH)):
        need(w.sha(p)==digest,'Input fingerprint drift: '+str(p))
    r=w.read(a.readiness_summary);need(r['status']=='W5_PARALLEL_READINESS_TECHNICAL_PASS_CONFIRMATORY_BLOCKED' and r['recommended_workers_provisional']==5 and r['scientific_replay_agreement']==32 and r['confirmatory_execution_authorised'] is False,'Readiness scope')
    c,history=b.verify(a);check_design(w.read(a.design),c,a.candidate)
    return c,history

def prepare(a,c,j,out):
    pf,protocol,baseline=w.check_local(c,a.kit,a.candidate,a.w2,a.um,out)
    n,s=j['network'],j['scenario'];out.mkdir();logging.disable(logging.INFO)
    sys.path.insert(0,str(a.candidate));import production_worker as backend
    if n=='UM':
        template=next(x for x in backend.jobs('technical') if x['scenario']==s)
        sim,_,raw,_,_,_=backend.prepare(a.um,a.w2,out,template);work=out/s
        hotspot_hash=baseline['candidate_inputs'][s]['sha256']
    else:
        sys.path.insert(0,str(a.w2));import runner,energy_model as em
        need(runner.checked(full=False)==protocol,'W2 runner mismatch')
        raw=pf.checked_file(a.w2,s+'/app.py',protocol['fingerprints'][s+'/app.py']).read_bytes()
        code,_=backend.startup.guarded_source(raw);need(w.digest(code)==w.GUARDED,'Guard source')
        work=out/s;work.mkdir();(work/'app.py').write_bytes(code)
        for name in ('flexible_depot_policy.py','charging_port_allocator.py','utp_graph.graphml','hotspot_locations.csv'):
            rel=s+'/'+name;shutil.copyfile(pf.checked_file(a.w2,rel,protocol['fingerprints'][rel]),work/name)
        os.chdir(work);sys.path.insert(0,str(work));sim=runner.load('w5_main_technical_utp',work/'app.py');em.configure_energy(sim,'E0');sim.initialise_benchmark()
        hotspot_hash=protocol['fingerprints'][s+'/hotspot_locations.csv']
    need(w.digest(raw)==w.RAW and w.sha(work/'app.py')==w.GUARDED and backend.verify_guards(sim,raw)==7,'Runtime guards')
    need((len(sim.G),sim.G.number_of_edges(),sim.G.is_directed())==w.SHAPES[n][:3],'Network shape')
    need(sim.INPUT_FINGERPRINTS['hotspots']['sha256']==hotspot_hash==w.sha(work/'hotspot_locations.csv'),'Scenario hotspot mismatch')
    need(sim.ARRIVAL_WINDOW_S==1800 and sim.MAX_WAIT_S==480 and sim.EXPERIMENT_CONFIG['S4']['vehicles']==12,'Operating point mismatch')
    roles=j['roles'];homes=[r for r,k in zip(roles,j['fleet']) for _ in range(k)];ports=dict(zip(roles,j['ports']))
    sim.TRIAL_SEEDS=[j['seed']];sim.CURRENT_SCENARIO='S4';sim.DEPOT_LAYOUT='three';sim.THREE_DEPOT_IDS=tuple(roles);sim.THREE_DEPOT_PROVENANCE='W5 technical integration only'
    sim.EXPERIMENT_CONFIG['S4']={**sim.EXPERIMENT_CONFIG['S4'],'requests':j['requests'],'initial_soc_range':[j['soc']]*2}
    sim.RESEARCH_CHARGER_PORT_COUNTS=ports.copy();sim.configure_research_depots(roles,homes);sim._make_run_id=lambda:j['id']
    need(sim._research_charger_port_mapping()==ports and [x['parking_id'] for x in sim.get_depot_allocation(12)]==homes,'Placement mismatch')
    return pf,sim,raw,backend,work,homes,ports

def validate(history,out,folder,j,payload,identity,sim=None):
    s=w.read(folder/'run_settings.json');expected=h.normalized(payload['settings'])
    need(folder.name==j['id'] and s['network_validation']==identity,'Run identity')
    need((folder/'canonical_requests.csv').read_bytes()==payload['canonical'] and w.sha(folder/'canonical_requests.csv')==identity['canonical_sha256'],'Canonical mismatch')
    for k in ('scenario_config','configured_seeds','research_configuration','research_initial_vehicle_depots','research_active_depots','parameters','input_files','backend_source','environment'):
        need(s[k]==expected[k],'Prepared metadata drift '+k)
    need(s['initial_fleet']==h.normalized(payload['fleet']) and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),'Archive shape or fleet')
    core=v.ledger(folder,h.profile(j,expected),j['requests'],j['seed'],0,j['algorithm'],j['id'],MAX_SIM,j['soc'])
    manifest=out/'historical_source_expectation.json';ex={'original_source_sha256':{'app.py':w.GUARDED}}
    if not manifest.exists():w.write(manifest,ex)
    need(w.read(manifest)==ex and w.digest(history)==h.HIST,'Historical validator binding')
    ns={'__name__':'w5_main_technical_validator','__file__':str(out/'historical_validator.py')};exec(compile(history,'<exact historical validator>','exec'),ns)
    ns.update(ROOT=out,MANIFEST=manifest,EXPECTED_REQUESTS=j['requests'],EXPECTED_SOC=j['soc'])
    old=ns['validate_archive'](folder,{'scenario_id':j['scenario'],'design_id':j['id'],'trial_index':0,'trial_seed':j['seed'],'algorithm':j['algorithm']},{'trial_seeds':[j['seed']],'designs':{j['id']:{'sites':j['roles'],'ports':dict(zip(j['roles'],j['ports'])),'fleet':j['fleet']}}},sim=sim)
    old.pop('results_dir')
    for k in ('canonical_sha256','completed_requests','unserved_requests'):need(old[k]==core[k],'Scientific validator disagreement '+k)
    return {'core':core,'historical':old}

def worker(a,c,history,j,out):
    need(j in jobs(),'Not a fixed technical job')
    t=time.monotonic();pf,sim,raw,backend,work,homes,ports=prepare(a,c,j,out)
    from flexible_depot_policy import select_feasible_station
    unit=q.self_test(select_feasible_station)
    def generate():
        od,records=sim.prepare_canonical_trial(j['requests'],demand_seed=sim.derive_trial_seed(j['seed'],'demand'),arrival_seed=sim.derive_trial_seed(j['seed'],'arrival'))
        need(len(od)==len(records)==len(set(od))==j['requests'],'Canonical count')
        need([x.request_id for x in records]==list(range(1,j['requests']+1)) and all((x.pickup_node,x.dropoff_node)==pair and x.pickup_node!=x.dropoff_node and 0<=x.arrival_time_s<=1800 and x.max_wait_s==480 and sim.nx.has_path(sim.G,*pair) for x,pair in zip(records,od)),'Canonical rows')
        return w.encode_trial(sim,records)
    canonical=generate();need(canonical==generate(),'Canonical reproducibility');digest=w.digest(canonical);need(digest not in {x['canonical_sha256'] for x in c['job_bindings']},'Pilot workload overlap');path=out/'canonical_expected.csv';path.write_bytes(canonical)
    ident={'job':j,'canonical_sha256':digest,'implementation_sha256':w.sha(Path(__file__)),'policy_sha256':POLICY,'contract_sha256':w.CONTRACT,'design_sha256':DESIGN,'original_app_sha256':w.RAW,'guarded_app_sha256':w.GUARDED,'technical_only':True,'confirmatory_authorised':False}
    old_settings=sim.build_run_settings
    def settings(*args,**kw):
        s=old_settings(*args,**kw);s['network_validation']=ident;return s
    sim.build_run_settings=settings
    def payload(run_id,fleet,trial,*,run_settings):return dict(run_id=run_id,fleet=[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],canonical=w.encode_trial(sim,trial),settings=h.normalized(run_settings))
    ns=dict(vars(sim));ns['prepare_run_output_files']=payload;exec(w.reset_prefix(raw),ns,ns)
    expected=ns['reset_run_state'](j['algorithm'],seed=j['seed'],scenario='S4',trial_index=0)
    w.check_payload(expected,{'job':j,'canonical_sha256':digest,'canonical_workload':str(path)},homes,ports,sim,ident)
    w.write(out/'prepared_job.json',{k:x for k,x in expected.items() if k!='canonical'})
    funcs=backend.original_functions(raw);methods=backend.extract_methods(raw)
    need(set(funcs)=={'run_headless','reset_to_trial','reset_run_state','prepare_run_output_files'} and set(methods)=={'advance','dispatch','step'},'Guard definitions')
    saved={k:getattr(sim,k) for k in funcs};saved_methods={k:getattr(sim.SharedRideEngine,k) for k in methods};original=sim.SharedRideEngine._research_select_station
    counters=collections.Counter(calls=0,changed=0,feasible=0,none=0);calls=0
    def queue_adapter(self,vehicle,final_node,remaining_service_energy_Wh,return_mass_kg,*,objective='time'):
        need(self.research_port_allocator is not None,'Missing allocator')
        snap=self.research_port_allocator.statistics();stations=[{'parking_id':str(row['parking_id']),'node':int(row['node'])} for row in self.b._v2_active_depots()]
        baseline=original(self,vehicle,final_node,remaining_service_energy_Wh,return_mass_kg,objective=objective)
        result=q.select_queue_pressure(baseline_selector=select_feasible_station,allocator_snapshot=snap,vehicle_id=vehicle.id,source_node=int(final_node),active_stations=stations,soc_Wh=float(vehicle.soc_Wh),reserve_Wh=float(self.b.BATTERY_CAPACITY_WH)*float(self.b.BATTERY_RESERVE_FRACTION),service_energy_Wh=remaining_service_energy_Wh,leg_predictor=lambda u,v:self._leg(u,v,return_mass_kg),objective=objective)
        need((baseline is None)==(result is None),'Policy changed feasible-set existence');counters['calls']+=1
        need(snap==self.research_port_allocator.statistics(),'Selector mutated allocator')
        if result is None:counters['none']+=1
        else:
            counters['feasible']+=1;counters['changed']+=int(result.parking_id!=baseline.parking_id)
        return result
    try:
        compiled={}
        for k,code in funcs.items():
            local={};exec(code,vars(sim),local);compiled[k]=local[k]
        def output(run_id,fleet,trial,*,run_settings):
            nonlocal calls
            need(calls==0 and payload(run_id,fleet,trial,run_settings=run_settings)==expected,'Live reset mismatch');calls+=1
            return compiled['prepare_run_output_files'](run_id,fleet,trial,run_settings=run_settings)
        sim.prepare_run_output_files=output
        for k in ('reset_run_state','reset_to_trial'):setattr(sim,k,compiled[k])
        for k,code in methods.items():
            local={};exec(code,vars(sim),local);setattr(sim.SharedRideEngine,k,local[k])
        if j['policy']=='queue_pressure_draft':sim.SharedRideEngine._research_select_station=queue_adapter
        else:need(sim.SharedRideEngine._research_select_station is original,'Baseline changed')
        need(sim.run_headless is saved['run_headless'],'Public guard changed')
        status=compiled['run_headless']('S4',j['algorithm'],0,max_sim_s=MAX_SIM,flush_every=200,record_velocity=False)
        folder=work/'results'/j['id'];need(calls==1 and status['status']=='completed' and Path(status['results_dir']).resolve()==folder.resolve(),'Incomplete technical run')
        record=validate(history,out,folder,j,expected,ident,sim=sim);need(record==validate(history,out,folder,j,expected,ident),'Live/disk disagreement')
        if j['policy']=='queue_pressure_draft':need(counters['calls']>0 and counters['feasible']>0,'Queue intervention not exercised')
    finally:
        for k,f in saved.items():setattr(sim,k,f)
        for k,f in saved_methods.items():setattr(sim.SharedRideEngine,k,f)
        sim.SharedRideEngine._research_select_station=original;sim.build_run_settings=old_settings
    need(backend.verify_guards(sim,raw)==7,'Guard restoration');pf.source_check(a.candidate,a.w2,a.um);pf.candidate_files(a.candidate)
    report={'status':'TECHNICAL_ARCHIVE_PASS','job':j,'validation':record,'archive_manifest':v.manifest(folder),'selector_counts':dict(counters),'policy_unit_tests':unit,'wall_s':time.monotonic()-t,'peak_rss_KiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'confirmatory_execution_authorised':False}
    w.write(out/'technical_report.json',report)

def audit(d,j,history):
    out=d/'runtime';r=w.read(out/'technical_report.json');p=w.read(out/'prepared_job.json');p['canonical']=(out/'canonical_expected.csv').read_bytes();ident=p['settings']['network_validation'];folder=out/j['scenario']/'results'/j['id']
    need(r['status']=='TECHNICAL_ARCHIVE_PASS' and r['job']==j and ident['job']==j and r['confirmatory_execution_authorised'] is False and ident['confirmatory_authorised'] is False,'Technical scope')
    need(v.manifest(folder)==r['archive_manifest'] and validate(history,out,folder,j,p,ident)==r['validation'],'Archive audit failure')
    return r

def controller(a,c,history):
    root=a.output;need(not root.exists() and root.parent.is_dir() and not any(root.is_relative_to(x) for x in (a.kit,a.candidate,a.w2,a.um)),'Fresh isolated output required')
    root.mkdir();js=jobs();v.durable(root/'plan.json',{'jobs':js,'technical_only':True,'confirmatory_execution_authorised':False,'implementation_sha256':w.sha(Path(__file__)),'design_sha256':DESIGN,'workers':WORKERS,'wall_limit_s':LIMIT})
    pending=list(js);active={};results=[];groups={};start=time.monotonic()
    with (root/'controller.lock').open('xb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            while pending or active:
                need(parallel.memory()[0]>=768*1024**2,'Memory floor');need(shutil.disk_usage(root).free>=c['disk_reserve_bytes']+b.BUFFER,'Disk floor')
                while pending and len(active)<WORKERS:
                    j=pending.pop(0);d=root/j['id'];d.mkdir();v.durable(d/'attempt.json',j);cmd=[sys.executable,'-B',str(Path(__file__).resolve()),'--technical-only','--output',str(root),'--child',j['id']]
                    for k in ARGS:cmd.extend(['--'+k.replace('_','-'),str(getattr(a,k))])
                    log=(d/'worker.log').open('xb')
                    try:proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,cwd=d,start_new_session=True,pass_fds=(lock.fileno(),),env={**os.environ,**parallel.ENV,'W5_TECH_PARENT':str(os.getpid()),'W5_TECH_LOCK':str(lock.fileno())})
                    except BaseException:log.close();raise
                    active[j['id']]=(proc,log,time.monotonic(),j,d);print('START',j['id'],flush=True)
                for jid,(proc,log,t,j,d) in list(active.items()):
                    if proc.poll() is None:need(time.monotonic()-t<LIMIT,'Timeout '+jid);continue
                    log.flush();os.fsync(log.fileno());log.close();active.pop(jid);need(proc.returncode==0,'Worker failed '+jid)
                    r=audit(d,j,history);digest=r['validation']['core']['canonical_sha256'];key=(j['network'],j['scenario'],j['requests']);need(groups.setdefault(key,digest)==digest,'Matched workload drift')
                    results.append({'job':j,'canonical_sha256':digest,'selector_counts':r['selector_counts'],'controller_wall_s':time.monotonic()-t,'peak_rss_KiB':r['peak_rss_KiB'],'duration_s':r['validation']['core']['duration_s'],'report_sha256':w.sha(d/'runtime'/'technical_report.json')});print('PASS',jid,r['selector_counts'],flush=True)
                if active:time.sleep(.2)
        finally:
            for proc,log,t,j,d in active.values():
                if proc.poll() is None:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                proc.wait();log.close()
    need(len(results)==16 and len(groups)==10 and len(set(groups.values()))==10,'Technical coverage mismatch')
    for n in w.ROLES:need(sum(x['selector_counts']['changed'] for x in results if x['job']['network']==n)>0,'Queue policy never changed selection on '+n)
    summary={'status':'W5_MAIN_INTEGRATION_TECHNICAL_PASS_CONFIRMATORY_BLOCKED','technical_jobs_completed':16,'distinct_workloads':10,'queue_policy_jobs':4,'queue_calls':sum(x['selector_counts']['calls'] for x in results),'queue_changed_choices':sum(x['selector_counts']['changed'] for x in results),'wall_s':time.monotonic()-start,'results':sorted(results,key=lambda x:x['job']['id']),'pilot_jobs_rerun':0,'confirmatory_jobs_executed':0,'confirmatory_execution_authorised':False}
    v.durable(root/'integration_summary.json',summary);print(w.canon(summary).decode(),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in (*ARGS,'output'):p.add_argument('--'+k.replace('_','-'),type=Path,required=True)
    p.add_argument('--technical-only',action='store_true');p.add_argument('--child',choices=[j['id'] for j in jobs()]);a=p.parse_args()
    need(a.technical_only,'Technical-only permission required')
    for k in (*ARGS,'output'):setattr(a,k,getattr(a,k).resolve())
    c,history=verify(a)
    if a.child:
        need(os.environ.get('W5_TECH_PARENT')==str(os.getppid()),'Controller-only child');fd=int(os.environ['W5_TECH_LOCK']);need(os.fstat(fd).st_ino==(a.output/'controller.lock').stat().st_ino,'Controller lock binding');fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        j=next(j for j in jobs() if j['id']==a.child);d=a.output/j['id'];need(w.read(d/'attempt.json')==j,'Attempt identity');worker(a,c,history,j,d/'runtime')
    else:controller(a,c,history)
if __name__=='__main__':main()
