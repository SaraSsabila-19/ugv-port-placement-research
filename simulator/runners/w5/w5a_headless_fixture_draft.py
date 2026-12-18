#!/usr/bin/env python3
"""W5.05C2: historical validator adapter and fixed single-request headless fixtures.
No pilot/confirmatory execution entry point; no random experimental workload.
"""
import argparse, ast, copy, json, sys, os, math, shutil
from pathlib import Path
import w5a_worker_draft as w
import w5a_controller_validator_draft as v

HIST='14f58c95f8b8d528ef1db08c623b63957c42fb27d0fbc7caabb50265209d23fe'
WORKER='8914edf47283a3d3e063bc7a937aa671edf09ddaf3bd19ba8984fbcbb71a3d63'
VALIDATOR='5d74fbc892da099c262b6f15355722ea6ad2dd0bd0939f8df6916a6d9659af8c'
DRY='99d7202974d5846ed3a187b0f2bd734be3b22798b36040b57997b9c0e4489c0c'
OD={'UTP':(6273985927,6273985936),'UM':(5748069130,10277481568)}
SEED=101
MAX_SIM=1200.
need=w.need

def historical_bytes(path):
    raw=path.read_bytes(); need(w.digest(raw)==HIST,'Historical validator fingerprint');return raw

def historical_archive(raw,case,folder,j,seeds,source_hash,sim=None):
    """Run exact historical function with local expectations; never call its main."""
    need(w.digest(raw)==HIST and not sys.flags.optimize,'Historical code or assertions mismatch')
    need(folder.parent.resolve()==(case/'nominal/results').resolve(),'Archive location')
    manifest=case/'historical_source_expectation.json'
    expected={'original_source_sha256':{'app.py':source_hash}}
    if not manifest.exists():w.write(manifest,expected)
    need(not manifest.is_symlink() and w.read(manifest)==expected,'Historical expectation drift')
    ns={'__name__':'w5_isolated_historical_validator','__file__':str(case/'historical_validator.py')}
    exec(compile(raw,'<exact historical validator>','exec'),ns)
    ns.update(ROOT=case,MANIFEST=manifest,EXPECTED_REQUESTS=j['requests'],EXPECTED_SOC=j['soc'])
    run={'scenario_id':'nominal','design_id':j['id'],'trial_index':j['seed_index'],'trial_seed':j['seed'],'algorithm':j['algorithm']}
    plan={'trial_seeds':list(seeds),'designs':{j['id']:{'sites':j['roles'],'ports':dict(zip(j['roles'],j['ports'])),'fleet':j['fleet']}}}
    result=ns['validate_archive'](folder,run,plan,sim=sim)
    # Relative identity survives a future controller rename from attempt to commit.
    result.pop('results_dir')
    return result

def normalized(x):return json.loads(w.canon(x))

def profile(j,settings):
    p={'role_ids':j['roles'],'initial_vehicle_home_ids':[r for r,n in zip(j['roles'],j['fleet']) for _ in range(n)],'charging_ports_by_station':dict(zip(j['roles'],j['ports'])),'operating_point':{'energy_model':settings['parameters']},'input_mapping':[('road_graph','graph'),('hotspots','hotspots')]}
    if j['network']=='UM':p['input_mapping'].append(('depot_registry','registry'))
    for k,n in p['input_mapping']:p[n]=settings['input_files'][k]
    return p

def dual_validate(raw,case,folder,j,seeds,payload,identity,max_sim,sim=None):
    s=w.read(folder/'run_settings.json')
    need(folder.name==j['id'] and s['network_validation']==identity,'Effective identity mismatch')
    need((folder/'canonical_requests.csv').read_bytes()==payload['canonical'] and w.sha(folder/'canonical_requests.csv')==identity['canonical_sha256'],'Canonical mismatch')
    expected=normalized(payload['settings'])
    for k in ('scenario_config','configured_seeds','research_configuration','research_initial_vehicle_depots','research_active_depots','parameters','input_files','backend_source','environment'):
        need(s[k]==expected[k],'Prepared metadata drift: '+k)
    need(s['initial_fleet']==normalized(payload['fleet']),'Initial fleet mismatch')
    need(all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),'Nonregular archive member')
    core=v.ledger(folder,profile(j,expected),j['requests'],j['seed'],j['seed_index'],j['algorithm'],j['id'],max_sim,j['soc'])
    old=historical_archive(raw,case,folder,j,seeds,v.GUARDED,sim=sim)
    for k in ('canonical_sha256','completed_requests','unserved_requests'):
        need(old[k]==core[k],'Historical/core disagreement: '+k)
    return {'core':core,'historical':old}

def synthetic_history(root,c,raw):
    results=[]; rejected=[]
    for n in w.ROLES:
        for regime in w.REGIMES:
            j=copy.deepcopy(next(b['job'] for b in c['job_bindings'] if b['job']['network']==n and b['job']['regime']==regime))
            case=root/(n+'_'+regime);parent=case/'nominal/results';parent.mkdir(parents=True)
            folder,b,p,ident=v.synthetic(parent,j)
            s=w.read(folder/'run_settings.json');s['backend_source']['snapshot_filename']='backend_source.py';v.put(folder/'run_settings.json',s);p['settings']=copy.deepcopy(s)
            vehicles=v.rows(folder/'vehicle_results.csv')
            for row in vehicles:
                row.update(reserve_policy_id='hard_floor_aux_shutdown_v4',corrected_output_schema_version=3,parked_load_requested_Wh=1,parked_load_served_Wh=1,parked_load_shed_Wh=0,low_energy_shutdown_events=0,low_energy_recovery_events=0,low_energy_shutdown_at_end=0)
            v.table(folder/'vehicle_results.csv',vehicles)
            summary=v.rows(folder/'run_summary.csv');summary[0].update(reserve_policy_id='hard_floor_aux_shutdown_v4',corrected_output_schema_version=3,pickup_wait_incomplete_count=0,total_parked_load_requested_Wh=12,total_parked_load_served_Wh=12,total_parked_load_shed_Wh=0,total_low_energy_shutdown_events=0,total_low_energy_recovery_events=0,vehicles_in_low_energy_shutdown_at_end=0,mean_deadline_limited_pickup_wait_s=100)
            v.table(folder/'run_summary.csv',summary)
            saved=(v.GUARDED,v.REQ);v.GUARDED=w.sha(folder/'backend_source.py');v.REQ=w.sha(folder/'requirements-freeze.txt')
            try:
                seeds=[w.seed(n,i) for i in range(4)]
                def check():return dual_validate(raw,case,folder,j,seeds,p,ident,14400.)
                result=check();need(result['core']['completed_requests']==1,'Synthetic count');results.append(j['id'])
                for name,field,value in [('vehicle_results.csv','parked_load_shed_Wh',2),('vehicle_results.csv','low_energy_shutdown_events',1),('vehicle_results.csv','low_energy_recovery_events',1),('vehicle_results.csv','low_energy_shutdown_at_end',1),('run_summary.csv','mean_deadline_limited_pickup_wait_s',481),('run_summary.csv','pickup_wait_incomplete_count',1),('run_summary.csv','total_parked_load_requested_Wh',99),('run_summary.csv','reserve_policy_id','wrong')]:
                    path=folder/name;orig=path.read_bytes();rows=v.rows(path);rows[0][field]=value;v.table(path,rows)
                    try:
                        try:check()
                        except AssertionError:rejected.append(j['id']+':'+field)
                        else:raise RuntimeError('Historical negative control accepted: '+field)
                    finally:path.write_bytes(orig)
                need(check()==result,'Synthetic restore drift')
            finally:v.GUARDED,v.REQ=saved
    return {'synthetic_archives_passed':results,'historical_negative_controls_rejected':rejected,'technical_headless_fixtures_executed':0,'pilot_simulations_executed':0,'confirmatory_simulations_executed':0,'execution_authorised':False}

def run_fixture(a,c,history):
    """Only fixed OD, seed 101, one request, 1200 simulated seconds maximum."""
    n=a.network;soc=a.soc;out=a.output.resolve();kit=a.kit.resolve();candidate=a.candidate.resolve();w2=a.w2.resolve();um=a.um.resolve()
    need(SEED not in {b['job']['seed'] for b in c['job_bindings']},'Technical seed overlaps W5 pilot')
    pf,protocol,baseline=w.check_local(c,kit,candidate,w2,um,out)
    need(w.sha(candidate/'frozen_validator.py')==HIST,'Candidate historical validator drift')
    sim,raw,backend,work=w.prepare_runtime(pf,protocol,baseline,candidate,w2,um,out,n)
    template=copy.deepcopy(next(b['job'] for b in c['job_bindings'] if b['job']['network']==n and b['job']['soc']==soc and b['job']['fleet_id']==('F0' if soc==.25 else 'Fplus') and b['job']['port_id']==('P0' if soc==.25 else 'Pminus')))
    w.configure_job(sim,template)
    j={**template,'id':f'W5C2-TECH-{n}-SOC{int(soc*100)}','requests':1,'seed':SEED,'seed_index':0,'pilot_only':False,'technical_fixture_only':True}
    sim.TRIAL_SEEDS=[SEED];sim._make_run_id=lambda:j['id'];sim.EXPERIMENT_CONFIG['S4']={**sim.EXPERIMENT_CONFIG['S4'],'requests':1}
    u,z=OD[n]
    need(u in sim.G and z in sim.G and u!=z and sim.nx.has_path(sim.G,u,z),'Fixed OD invalid')
    def fixed(count,**kw):
        need(count==1 and sim.EXPERIMENT_CONFIG['S4']['requests']==1 and sim.TRIAL_SEEDS==[SEED],'Fixture scope escaped')
        return [(u,z)],(sim.CanonicalRequest(1,u,z,0.,480),)
    def blocked(*args,**kw):raise RuntimeError('Random experimental workload disabled in technical fixture')
    sim.prepare_canonical_trial=fixed;sim.generate_trial_demand=blocked;sim.generate_trial_arrival_schedule=blocked
    canonical=w.encode_trial(sim,fixed(1)[1]);identity={'job':j,'contract_sha256':w.CONTRACT,'fixture_harness_sha256':w.sha(Path(__file__)),'worker_sha256':WORKER,'terminal_validator_sha256':VALIDATOR,'historical_validator_sha256':HIST,'original_app_sha256':w.RAW,'guarded_app_sha256':w.GUARDED,'canonical_sha256':w.digest(canonical),'technical_fixture_only':True,'pilot_only':False,'pilot_execution_authorised':False,'confirmatory_authorised':False}
    need(identity['canonical_sha256'] not in {b['canonical_sha256'] for b in c['job_bindings']},'Technical workload overlaps W5 pilot')
    original_settings=sim.build_run_settings
    def settings(*args,**kw):
        s=original_settings(*args,**kw);s['network_validation']=identity;return s
    sim.build_run_settings=settings
    def payload(run_id,fleet,trial,*,run_settings):
        return {'run_id':run_id,'fleet':[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],'canonical':w.encode_trial(sim,trial),'settings':normalized(run_settings)}
    ns=dict(vars(sim));ns['prepare_run_output_files']=payload;exec(w.reset_prefix(raw),ns,ns)
    expected=ns['reset_run_state']('greedy',seed=SEED,scenario='S4',trial_index=0)
    need(expected['run_id']==j['id'] and expected['canonical']==canonical and len(expected['fleet'])==12 and all(x['soc_Wh']==9000*soc for x in expected['fleet']),'Fixture prefix mismatch')
    w.write(out/'prepared_fixture.json',{k:val for k,val in expected.items() if k!='canonical'});(out/'canonical_expected.csv').write_bytes(canonical)
    fn=backend.original_functions(raw);methods=backend.extract_methods(raw)
    need(set(fn)=={'run_headless','reset_to_trial','reset_run_state','prepare_run_output_files'} and set(methods)=={'advance','dispatch','step'},'Unexpected restored function set')
    saved={k:getattr(sim,k) for k in fn};saved_methods={k:getattr(sim.SharedRideEngine,k) for k in methods}
    output_calls=0
    try:
        compiled={}
        for k,code in fn.items():
            local={};exec(code,vars(sim),local);compiled[k]=local[k]
        def guarded_output(run_id,fleet,trial,*,run_settings):
            nonlocal output_calls
            actual=payload(run_id,fleet,trial,run_settings=run_settings)
            need(output_calls==0 and actual==expected,'Actual reset differs from verified fixture preparation')
            output_calls+=1
            return compiled['prepare_run_output_files'](run_id,fleet,trial,run_settings=run_settings)
        sim.prepare_run_output_files=guarded_output
        for k in ('reset_run_state','reset_to_trial'):setattr(sim,k,compiled[k])
        for k,code in methods.items():
            local={};exec(code,vars(sim),local);setattr(sim.SharedRideEngine,k,local[k])
        need(sim.run_headless is saved['run_headless'],'Public headless guard changed')
        status=compiled['run_headless']('S4','greedy',0,max_sim_s=MAX_SIM,flush_every=200,record_velocity=False)
        folder=work/'results'/j['id'];need(output_calls==1 and status['status']=='completed' and Path(status['results_dir']).resolve()==folder.resolve(),'Fixture headless completion mismatch')
        result=dual_validate(history,out,folder,j,[SEED],expected,identity,MAX_SIM,sim=sim)
        need(result['core']['completed_requests']==1 and result['core']['unserved_requests']==0,'Fixture request not completed')
        # Revalidate from disk without the live simulator as a resume check.
        need(dual_validate(history,out,folder,j,[SEED],expected,identity,MAX_SIM)==result,'Disk validation differs from live validation')
    finally:
        for k,f in saved.items():setattr(sim,k,f)
        for k,f in saved_methods.items():setattr(sim.SharedRideEngine,k,f)
    need(backend.verify_guards(sim,raw)==7,'Post-fixture guards failed')
    pf.source_check(candidate,w2,um);pf.candidate_files(candidate)
    report={'status':'W5_05C2_FIXED_HEADLESS_FIXTURE_PASS','network':n,'soc':soc,'fixture_id':j['id'],'fixture_only':True,'seed':SEED,'fixed_od':[u,z],'manual_requests':1,'completed_requests':1,'max_sim_s':MAX_SIM,'pilot_simulations_executed':0,'confirmatory_simulations_executed':0,'execution_authorised':False,'historical_validator_sha256':HIST,'guards_restored':True,'validation':result,'archive_manifest':v.manifest(folder),'wall_time_s':status['wall_time_s']}
    w.write(out/'headless_fixture_report.json',report);print(json.dumps({k:val for k,val in report.items() if k!='archive_manifest'},indent=2),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--contract',required=True,type=Path);p.add_argument('--historical',required=True,type=Path);p.add_argument('--dry-report',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--offline',action='store_true');p.add_argument('--network',choices=list(w.ROLES));p.add_argument('--soc',type=float,choices=[.25,.75]);p.add_argument('--kit',type=Path);p.add_argument('--candidate',type=Path);p.add_argument('--w2',type=Path);p.add_argument('--um',type=Path);a=p.parse_args()
    need(sys.dont_write_bytecode and not sys.flags.optimize,'Use -B without -O');need(w.sha(Path(w.__file__))==WORKER and w.sha(Path(v.__file__))==VALIDATOR,'Draft implementation drift');c=w.read_contract(a.contract);raw=historical_bytes(a.historical);need(w.sha(a.dry_report)==DRY,'C1 report drift');need(not a.output.exists(),'Output must be fresh')
    if a.offline:
        need(a.network is None and a.soc is None,'Conflicting scope');a.output.mkdir();report=synthetic_history(a.output,c,raw);need(len(report['synthetic_archives_passed'])==4 and len(report['historical_negative_controls_rejected'])==32,'Offline coverage');report['status']='W5_05C2_HISTORICAL_DRY_TESTS_PASS';w.write(a.output/'historical_dry_report.json',report);print(json.dumps(report,indent=2))
    else:
        need(all(x is not None for x in (a.network,a.soc,a.kit,a.candidate,a.w2,a.um)),'Fixed fixture arguments required');run_fixture(a,c,raw)
if __name__=='__main__':main()
