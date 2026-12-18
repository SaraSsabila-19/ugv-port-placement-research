#!/usr/bin/env python3
"""Production adaptation of W5.08 worker; only the release controller may call it."""
import collections, resource, time
from pathlib import Path
import w5_main_integration_check as i
from w5_main_integration_check import w,v,h,q,need,prepare,validate,MAX_SIM,POLICY,DESIGN
def worker(a,c,history,binding,out,identity):
    j=binding['job'];need(identity['job']==j,'Job identity')
    t=time.monotonic();pf,sim,raw,backend,work,homes,ports=prepare(a,c,j,out)
    sim.THREE_DEPOT_PROVENANCE="W5 release-bound allocation; registered seed index recorded in network_validation"
    from flexible_depot_policy import select_feasible_station
    unit=q.self_test(select_feasible_station)
    def generate():
        od,records=sim.prepare_canonical_trial(j['requests'],demand_seed=sim.derive_trial_seed(j['seed'],'demand'),arrival_seed=sim.derive_trial_seed(j['seed'],'arrival'))
        need(len(od)==len(records)==len(set(od))==j['requests'],'Canonical count')
        need([x.request_id for x in records]==list(range(1,j['requests']+1)) and all((x.pickup_node,x.dropoff_node)==pair and x.pickup_node!=x.dropoff_node and 0<=x.arrival_time_s<=1800 and x.max_wait_s==480 and sim.nx.has_path(sim.G,*pair) for x,pair in zip(records,od)),'Canonical rows')
        return w.encode_trial(sim,records)
    canonical=generate();need(canonical==generate(),'Canonical reproducibility');digest=w.digest(canonical);need(digest not in {x['canonical_sha256'] for x in c['job_bindings']},'Pilot workload overlap');path=out/'canonical_expected.csv';path.write_bytes(canonical)
    ident=identity
    need(digest==binding['canonical_sha256']==ident['canonical_sha256'] and canonical==Path(binding['canonical_workload']).read_bytes(),'Release-bound workload mismatch')
    old_settings=sim.build_run_settings
    def settings(*args,**kw):
        s=old_settings(*args,**kw);s['network_validation']=ident;return s
    sim.build_run_settings=settings
    def payload(run_id,fleet,trial,*,run_settings):return dict(run_id=run_id,fleet=[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],canonical=w.encode_trial(sim,trial),settings=h.normalized(run_settings))
    ns=dict(vars(sim));ns['prepare_run_output_files']=payload;exec(w.reset_prefix(raw),ns,ns)
    expected=ns['reset_run_state'](j['algorithm'],seed=j['seed'],scenario='S4',trial_index=0)
    w.check_payload(expected,{'job':{**j,'seed_index':0},'canonical_sha256':digest,'canonical_workload':binding['canonical_workload']},homes,ports,sim,ident)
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
        # Zero feasible selector calls are a valid outcome, never a reason to drop a seed.
    finally:
        for k,f in saved.items():setattr(sim,k,f)
        for k,f in saved_methods.items():setattr(sim.SharedRideEngine,k,f)
        sim.SharedRideEngine._research_select_station=original;sim.build_run_settings=old_settings
    need(backend.verify_guards(sim,raw)==7,'Guard restoration');pf.source_check(a.candidate,a.w2,a.um);pf.candidate_files(a.candidate)
    report={'status':'W5_RELEASE_ARCHIVE_PASS','job':j,'validation':record,'archive_manifest':v.manifest(folder),'selector_counts':dict(counters),'policy_unit_tests':unit,'wall_s':time.monotonic()-t,'peak_rss_KiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'confirmatory_execution_authorised':ident['confirmatory_authorised']}
    w.write(out/'technical_report.json',report)
