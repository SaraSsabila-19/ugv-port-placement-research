"""Candidate one-job worker. Offline release lock prohibits execution in this package.
No import of engine until after authenticated stage/job checks.
"""
import ast,hashlib,json,math,os,sys,time,resource
from pathlib import Path
from w9_design import need
from w9_guarded_preparation import initialise,ensure_canonical,prepare_payload,check_guards,check_manifest,sha,read,encode,RAW_SHA
from w9_runtime_adapter import PlanObserver
from w9_terminal import validate,diagnostics
from w9_replay_compare import load_authenticated_archive,compare_results

FUNCS={'run_headless','reset_to_trial','reset_run_state','prepare_run_output_files'}
METHODS={'step','advance','dispatch'}

def compile_restoration(raw,candidate):
    """Verify exact AST equivalence except the guard; compile, never execute."""
    need(hashlib.sha256(raw).hexdigest()==RAW_SHA,'Original engine hash')
    r,c=ast.parse(raw),ast.parse(candidate);check_guards(candidate)
    def cls(t):return next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='SharedRideEngine')
    def pick(body,names):
        d={n.name:n for n in body if isinstance(n,ast.FunctionDef) and n.name in names};need(set(d)==names,'Restore inventory');return d
    def block(a,b,names):
        d,e=pick(a,names),pick(b,names);out={}
        for k in sorted(names):
            n,m=d[k],e[k];need(ast.dump(n.args)==ast.dump(m.args) and [ast.dump(x) for x in n.body]==[ast.dump(x) for x in m.body[1:]],'Restored definition drift '+k)
            need(not n.decorator_list and not m.decorator_list,'Unexpected decorator')
            out[k]=compile(ast.Module(body=[n],type_ignores=[]),'<verified original '+k+'>','exec')
        return out
    return block(r.body,c.body,FUNCS),block(cls(r).body,cls(c).body,METHODS)

class DirectionGuard:
    def __init__(self,sim,network):self.sim=sim;self.network=network;self.saved={};self.calls=0;self.rejections=0
    def enable(self):
        need(not self.saved,'Guard double activation')
        operational=self.sim.ROUTING_G if self.network=='UTP' else self.sim.G;need(operational.is_directed(),'Operational graph must be directed')
        for key in ('shortest_path','single_source_dijkstra','single_source_dijkstra_path_length'):
            fn=getattr(self.sim.nx,key);self.saved[key]=fn
            def guard(*a,_fn=fn,**kw):
                g=a[0] if a else kw.get('G')
                if g is not operational:
                    self.rejections+=1;raise RuntimeError('Unexpected operational routing graph')
                self.calls+=1;return _fn(*a,**kw)
            setattr(self.sim.nx,key,guard)
    def restore(self):
        for k,f in self.saved.items():setattr(self.sim.nx,k,f)
        self.saved.clear()
    def report(self):return {'routing_calls_checked':self.calls,'routing_graph_rejections':self.rejections,'guard_restored':not self.saved}

def original_reference_paths(root,ref):
    if ref['job']['network']=='UM':
        from w9_guarded_preparation import evidence_path
        return evidence_path(ref['archive_path']),evidence_path(ref['receipt_path'])
    from w9_guarded_preparation import paths,T1D_SHA,checked
    dl,_=paths();rel=checked(dl/'T1D_01B_LOCAL_fticw1yg/T1D_02I_FINAL_qej5e4sr/T1D_RELEASE_CANDIDATE.json',T1D_SHA)
    p=rel.parent/'campaign'/'commits'/ref['execution_id'];return p/'archive.zip',p/'controller_receipt.json'

def replay_job(row):
    r=row['reference'];j=r['job'];return {**j,'job_id':j['id'],'soc_milli':round(j['soc']*1000),'total_ports':sum(j['ports']),'canonical_sha256':r['canonical_sha256']}

def replay_context(settings,job):
    return {'job_id':job['job_id'],'scenario':job['scenario'],'canonical_sha256':job['canonical_sha256'],'engine_sha256':settings['backend_source']['sha256'],'engine_size':settings['backend_source']['size_bytes'],'operating_system':settings['environment']['operating_system'],'identity':settings['network_validation']}

def run_bound_job(root,attempt,row,workload,identity,permit):
    # This check is BEFORE all preparation and execution restoration.
    from w9_stage_control import check_permit
    check_permit(root,row,identity,permit)
    root=Path(root).resolve();attempt=Path(attempt).resolve();need(attempt.is_dir() and not any(attempt.iterdir()),'Attempt must be empty')
    replay=row['category']=='TQ_REPLAY';j=replay_job(row) if replay else row.copy();observed=not replay or row['override_mode']=='nominal_observed'
    reference=None
    if replay:
        ref=row['reference'];ap,rp=original_reference_paths(root,ref);rec,reference=load_authenticated_archive(ap,rp,ref['receipt_sha256'],ref['archive_sha256'])
        oldsettings=read(root/'historical_settings'/j['network']/(j['job_id']+'.json'))
        prefix=f"runtime/{j['scenario']}/results/{j['job_id']}/";need(json.loads(reference[prefix+'run_settings.json'])==oldsettings,'Historical settings drift')
        need(reference[prefix+'canonical_requests.csv']==workload,'Historical workload drift')
    sim,raw,work,candidate=initialise(root,attempt/'runtime',j['network'],j['scenario'],j['model'],override=observed)
    b,h=ensure_canonical(sim,j);need(b==workload and h==j['canonical_sha256'],'Release-bound canonical bytes differ')
    old_settings=sim.build_run_settings
    def settings(*a,**kw):
        d=old_settings(*a,**kw);d['network_validation']=identity;return d
    sim.build_run_settings=settings
    prep,expected=prepare_payload(sim,raw,j,b,return_capture=True)
    if replay:need(prep['fleet_sha256']==hashlib.sha256(json.dumps(oldsettings['initial_fleet'],sort_keys=True).encode()).hexdigest(),'Historical fleet drift')
    (attempt/'prepared_job.json').write_text(json.dumps({**prep,'settings':expected['settings'],'fleet':expected['fleet']},sort_keys=True,allow_nan=False)+'\n')
    (attempt/'canonical_expected.csv').write_bytes(b)
    funcs,methods=compile_restoration(raw,(work/'app.py').read_bytes());saved={k:getattr(sim,k) for k in funcs};sm={k:getattr(sim.SharedRideEngine,k) for k in methods};guard=DirectionGuard(sim,j['network']);observer=PlanObserver(sim) if observed else None;calls=0;t=time.monotonic();trace=None;original_start=sim.SharedRideEngine._start_leg
    try:
        compiled={}
        for k,code in funcs.items():
            loc={};exec(code,vars(sim),loc);compiled[k]=loc[k]
        def output(run_id,fleet,trial,*,run_settings):
            nonlocal calls
            payload={'run_id':run_id,'fleet':[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],'canonical':encode(sim,trial),'settings':run_settings}
            need(calls==0 and payload==expected,'Live reset differs from isolated capture');calls+=1
            result=compiled['prepare_run_output_files'](run_id,fleet,trial,run_settings=run_settings);guard.enable();return result
        sim.prepare_run_output_files=output
        for k in ('reset_to_trial','reset_run_state'):setattr(sim,k,compiled[k])
        for k,code in methods.items():
            loc={};exec(code,vars(sim),loc);setattr(sim.SharedRideEngine,k,loc[k])
        if row['category']=='TQ_COVERAGE' and j['model']=='ESOGU':
            from w9_energy_trace import Trace
            trace=Trace();live_advance=sim.SharedRideEngine.advance
            def traced_start(engine,m):
                ok=original_start(engine,m)
                if ok:trace.start(m.id,engine.states[m.id].leg)
                return ok
            def traced_advance(engine,m,budget,start):
                before=len(engine.leg_execution_events);ans=live_advance(engine,m,budget,start);trace.finished(engine.leg_execution_events[before:]);return ans
            sim.SharedRideEngine._start_leg=traced_start;sim.SharedRideEngine.advance=traced_advance
        sim._W9_PLAN_OBSERVER=observer
        need(sim.run_headless is saved['run_headless'],'Public headless entry point changed')
        st=compiled['run_headless']('S4','greedy',0,max_sim_s=14400,flush_every=200,record_velocity=False)
        folder=work/'results'/j['job_id'];need(calls==1 and st['status']=='completed' and Path(st['results_dir']).resolve()==folder.resolve(),'Incomplete run')
        terminal=validate(root,attempt,folder,j,expected,sha(work/'app.py'))
        diag=diagnostics(folder,j,observer,terminal['core']);need(not observed or sum(v['calls'] for v in diag['vehicles'])>0,'No selector observer calls')
    finally:
        guard.restore();sim._W9_PLAN_OBSERVER=None;sim.SharedRideEngine._start_leg=original_start
        for k,v in saved.items():setattr(sim,k,v)
        for k,v in sm.items():setattr(sim.SharedRideEngine,k,v)
        sim.build_run_settings=old_settings
    check_guards((work/'app.py').read_bytes());need(all(getattr(sim,k) is v for k,v in saved.items()) and all(getattr(sim.SharedRideEngine,k) is v for k,v in sm.items()),'Runtime guard restoration');need(guard.rejections==0,'Routing guard rejection')
    # Endpoint-based independent distance audit, not a recorded route trace.
    from t1d_direction_audit import DirectionAuditor
    graph=work/('utp_graph.graphml' if j['network']=='UTP' else 'UM_road_graph.graphml');audit=DirectionAuditor.from_graphml(graph,expected['settings']['input_files']['road_graph']['sha256']);direction,_=audit.audit_leg_csv((folder/'leg_execution_events.csv').read_bytes(),j['job_id'],'directed')
    energy_trace=None
    if trace is not None:
        import csv
        from w9_energy_trace import verify
        with (folder/'leg_execution_events.csv').open(newline='') as stream:ledger=list(csv.DictReader(stream))
        energy_trace={'samples':trace.samples,'verification':verify(trace.samples,expected['settings']['parameters'],audit.directed,ledger)}
    parity=None
    if replay:
        prefix=f"runtime/{j['scenario']}/results/{j['job_id']}/";actual={prefix+p.name:p.read_bytes() for p in folder.iterdir()};parity=compare_results(reference,actual,replay_context(oldsettings,j),replay_context(expected['settings'],j),read(root/'evidence/T1D_replay_volatile_allowlist.json'))
    check_manifest(candidate)
    result={'status':'CANDIDATE_TERMINAL_PASS','wrapper_job':row,'identity':identity,'terminal':terminal,'routing_guard':guard.report(),'direction_audit':direction,'replay_parity':parity,'diagnostics':diag,'ESOGU_energy_trace':energy_trace,'wall_s':time.monotonic()-t,'peak_worker_rss_bytes':int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)*1024}
    (attempt/'worker_result.json').write_text(json.dumps(result,sort_keys=True,allow_nan=False)+'\n');return result
