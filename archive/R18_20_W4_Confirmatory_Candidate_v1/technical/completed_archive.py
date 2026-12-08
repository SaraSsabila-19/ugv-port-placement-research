"""One fixed-request headless technical fixture, isolated Linux child only.
Never invokes W2 campaign worker, fresh demand generation, server, or scheduler.
"""
import ast, csv, hashlib, json, math, os, sys, multiprocessing as mp, shutil
from pathlib import Path
from collections import Counter
from receipt_staging import FILES, need, sha, digest, read, rows, extracted, reject
from engine_fixtures import extract_methods

RUN_ID='R18.13B-TECHNICAL-ONLY'
SEED=101
FIXED_OD=(475484761,5738067756)
BASE_FILES=FILES|{'charging_port_stats.json','headless_status.json','shared_ride_model.json','leg_execution_events.csv','passenger_events.csv','dispatch_invocation_events.csv','energy_feasibility_summary.csv','pool_energy_summary.csv'}
OPTIONAL={'pool_plan_events.csv','timing.csv','cost_diagnostics.csv','request_wait_diagnostics.csv','vehicle_soc_snapshots.csv'}

def near(a,b,tol=1e-5):
    return math.isclose(float(a),float(b),rel_tol=0,abs_tol=tol)

def manifest(folder):
    need(folder.is_dir() and not folder.is_symlink(),'Invalid fixture archive')
    paths=list(folder.iterdir()); names={p.name for p in paths}
    need(BASE_FILES<=names<=BASE_FILES|OPTIONAL,'Missing or unexpected archive files: '+str((BASE_FILES-names,names-(BASE_FILES|OPTIONAL))))
    need(all(p.is_file() and not p.is_symlink() for p in paths),'Nonregular archive entry')
    return {p.name:digest(p) for p in sorted(paths)}

def validate(folder,receipt,identity,profile):
    need(receipt.get('kind')=='R18.13B_COMPLETED_TECHNICAL_FIXTURE' and receipt.get('fixture_completed') is True and receipt.get('experimental_completion') is False and receipt.get('simulation_authorised') is False and receipt.get('validation_only') is True,'Receipt scope violation')
    need(receipt['identity']==identity and receipt['archive_id']==RUN_ID==folder.name,'Receipt identity mismatch')
    need(receipt['archive_checksums']==manifest(folder),'Archive checksum mismatch')
    s=read(folder/'run_settings.json');status=read(folder/'headless_status.json');port=read(folder/'charging_port_stats.json')
    need(s['network_validation']==identity and s['run_id']==RUN_ID and status['run_id']==RUN_ID and status['status']=='completed' and status['error'] is None,'Wrong persisted run identity/status')
    a=identity['algorithm'];need(s['algorithm']==status['algorithm']==a and s['scenario']==status['scenario']=='S4' and s['trial_index']==status['trial_index']==0 and s['configured_seeds']['TRIAL_SEED']==status['trial_seed']==SEED,'Run setting mismatch')
    need(s['scenario_config']['requests']==1 and s['scenario_config']['vehicles']==12 and s['scenario_config']['initial_soc_range']==[.25,.25],'Fixture workload/fleet mismatch')
    need(s['execution']['mode']=='headless' and s['execution']['max_sim_s']==1200.0 and s['execution']['velocity_log_enabled'] is False,'Fixture execution bounds mismatch')
    for k,p in [('road_graph','graph'),('hotspots','hotspots'),('depot_registry','registry')]:need(s['input_files'][k]['sha256']==profile[p]['sha256'],'Wrong input hash: '+k)
    need(s['backend_source']['sha256']==identity['guarded_app_sha256']==digest(folder/'backend_source.py'),'Wrong backend')
    need(s['environment']['package_snapshot']['sha256']==digest(folder/'requirements-freeze.txt')=='01c6f428bf006f18b6d2658abb7c4cea94439540423d2360396f1508ac39be4d','Wrong frozen requirements')
    cfg=s['research_configuration']; homes=profile['initial_vehicle_home_ids']; ports=profile['charging_ports_by_station']
    need(s['research_active_depots']==profile['role_ids'] and s['research_initial_vehicle_depots']==homes and cfg['initial_vehicle_parking_ids']==homes and cfg['charging_ports_by_station']==port['research_charger_ports']==ports,'Wrong placement or ports')
    need(s['research_configuration_sha256']==sha(json.dumps(cfg,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()),'Wrong configuration hash')
    need(s['research_initial_vehicle_counts']==dict(Counter(homes)),'Wrong home counts')
    v=rows(folder/'vehicle_results.csv');q=rows(folder/'request_results.csv');ass=rows(folder/'assignment_events.csv');summary=rows(folder/'run_summary.csv');w=rows(folder/'canonical_requests.csv');legs=rows(folder/'leg_execution_events.csv');charge=rows(folder/'charging_events.csv')
    need(len(v)==12 and len(summary)==len(q)==len(ass)==len(w)==1 and len(legs)>=2 and charge,'Missing final rows')
    wh=digest(folder/'canonical_requests.csv');need(s['canonical_workload']=={'filename':'canonical_requests.csv','sha256':wh,'request_count':1} and (folder/'canonical_requests.sha256').read_text()==wh+'  canonical_requests.csv\n','Wrong workload hash')
    need((int(w[0]['request_id']),int(w[0]['pickup_node']),int(w[0]['dropoff_node']),float(w[0]['arrival_time_s']),int(w[0]['max_wait_s']))==(1,*FIXED_OD,0.,480),'Unexpected canonical request')
    for row in v+q+ass+summary:
        need(row['run_id']==RUN_ID and row['algorithm']==a and int(row['trial_seed'])==SEED,'Wrong terminal CSV identity')
    vs=sorted(v,key=lambda x:int(x['vehicle_id']));need([int(x['vehicle_id']) for x in vs]==list(range(1,13)) and [x['home_depot_id'] for x in vs]==homes,'Wrong terminal vehicle identity')
    need([(int(x['vehicle_id']),x['home_depot_id'],int(x['home_depot_node'])) for x in vs]==[(i+1,x['home_depot_id'],int(x['home_depot_node'])) for i,x in enumerate(s['initial_fleet'])],'Home node mismatch')
    need(all(float(x['soc_Wh'])==2250. for x in s['initial_fleet']),'Initial battery mismatch')
    for x in vs:
        need(1800-1e-5<=float(x['minimum_SOC_Wh'])<=float(x['final_SOC_Wh'])+1e-5<=9000+1e-5,'Reserve/SOC error')
        need(near(2250+float(x['energy_charged_Wh'])-float(x['energy_consumed_Wh']),x['final_SOC_Wh']), 'Battery balance error')
    rr=q[0];ss=summary[0];need(int(rr['request_id'])==int(ass[0]['request_id'])==1 and rr['vehicle_id']==ass[0]['vehicle_id'] and rr['request_completed']=='1' and rr['completion_status']=='completed' and rr['maximum_wait_violation']=='0','Request lifecycle error')
    need(0<=float(rr['pickup_time_s'])<=480 and float(rr['pickup_time_s'])<float(rr['dropoff_time_s'])<=float(status['simulation_time_s'])<=1200.,'Request timing mismatch')
    need(int(status['completed_requests'])==int(ss['completed_requests'])==int(ss['spawned_requests'])==1 and int(ss['uncompleted_requests'])==0,'Completion totals mismatch')
    for k in ['energy_consumed_Wh','energy_charged_Wh','total_distance_km']:
        sk=k if k=='total_distance_km' else 'total_'+k
        need(near(math.fsum(float(x[k]) for x in vs),ss[sk],1e-3),'Fleet total error '+k)
    need(near(math.fsum(float(x['energy_charged_Wh']) for x in charge),ss['total_energy_charged_Wh'],1e-3) and near(1000*math.fsum(float(x['grid_energy_kWh']) for x in charge),ss['total_grid_import_Wh'],1e-3),'Charging total mismatch')
    stops=rows(folder/'passenger_events.csv')
    need([x['event'] for x in stops]==['pickup','dropoff'] and [int(x['node']) for x in stops]==list(FIXED_OD) and all(int(x['request_id'])==1 and near(x['speed_m_s'],0.) for x in stops),'Passenger stop evidence mismatch')
    err=max(abs(float(x['predicted_driving_energy_Wh'])-float(x['executed_driving_energy_Wh'])) for x in legs)
    need(err<1e-5 and near(math.fsum(float(x['executed_driving_energy_Wh']) for x in legs),ss['driving_Wh'],1e-3),'Leg ledger mismatch')
    return {'completed':1,'vehicles':12,'legs':len(legs),'canonical_sha256':wh,'duration_s':float(status['simulation_time_s']),'minimum_soc_Wh':min(float(x['minimum_SOC_Wh']) for x in vs),'max_leg_energy_error_Wh':err,'grid_Wh':float(ss['total_grid_import_Wh']),'battery_charged_Wh':float(ss['total_energy_charged_Wh'])}

def original_functions(raw):
    # Compile exact frozen definitions. No modifications to original source.
    names=('run_headless','reset_to_trial','reset_run_state','prepare_run_output_files')
    tree=ast.parse(raw); selected={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names}
    need(set(selected)==set(names),'Frozen headless functions missing')
    return {name:compile(ast.Module(body=[n],type_ignores=[]),'<frozen '+name+'>','exec') for name,n in selected.items()}

def child(sim,profile,s,c,a,raw,runner_raw,validator_raw,case,identity):
    # Executed only in a separate forked process, never in the parent app.
    need(not sys.flags.optimize,'Assertions must be enabled')
    work=case/s;work.mkdir(parents=True)
    # The original metadata builder fingerprints the adjacent allocator.
    original_app=Path(sim.__file__).resolve()
    need(digest(original_app)==identity['guarded_app_sha256'],'Guarded source changed')
    for name in ('app.py','charging_port_allocator.py','flexible_depot_policy.py'):
        shutil.copyfile(original_app.parent/name,work/name)
    os.chdir(work);sim.__file__=str(work/'app.py')
    sim.EXPERIMENT_CONFIG['S4']={**sim.EXPERIMENT_CONFIG['S4'],'requests':1}
    sim.TRIAL_SEEDS=[SEED]
    sim._make_run_id=lambda:RUN_ID
    original_settings=sim.build_run_settings
    def settings(*args,**kwargs):
        out=original_settings(*args,**kwargs);out['network_validation']=identity;return out
    sim.build_run_settings=settings
    def fixed(count,**kwargs):
        need(count==1 and sim.EXPERIMENT_CONFIG['S4']['requests']==1,'Fixture scope escaped')
        return [FIXED_OD],(sim.CanonicalRequest(1,*FIXED_OD,0.,480),)
    def blocked(*args,**kwargs):raise RuntimeError('Random experimental demand disabled')
    sim.prepare_canonical_trial=fixed;sim.generate_trial_demand=blocked;sim.generate_trial_arrival_schedule=blocked
    g=vars(sim)
    for name,code in original_functions(raw).items():
        local={};exec(code,g,local)
        # Do not enable the module's public headless entry point.
        if name=='run_headless': headless=local[name]
        else:setattr(sim,name,local[name])
    for name,code in extract_methods(raw).items():
        local={};exec(code,g,local);setattr(sim.SharedRideEngine,name,local[name])
    status=headless('S4',a,0,max_sim_s=1200.,flush_every=200,record_velocity=False)
    folder=work/'results'/RUN_ID
    need(status['status']=='completed' and Path(status['results_dir']).resolve()==folder.resolve(),'Headless fixture incomplete')
    # Reuse historical numerical validator with local, candidate-specific expectation.
    # The frozen validator and W2 manifest on disk remain untouched.
    ns={'__name__':'r18_13b_local_validator','__file__':str(case/'validator_w2.py')}
    exec(compile(validator_raw,'<frozen validator_w2>','exec'),ns)
    mpth=case/'validation_source_expectation.json';mpth.write_text(json.dumps({'original_source_sha256':{'app.py':identity['guarded_app_sha256']}}))
    ns.update(ROOT=case,MANIFEST=mpth,EXPECTED_REQUESTS=1,EXPECTED_SOC=.25)
    old_result=ns['validate_archive'](folder,{'scenario_id':s,'design_id':'technical','trial_index':0,'trial_seed':SEED,'algorithm':a},{'trial_seeds':[SEED],'designs':{'technical':{'sites':profile['role_ids'],'ports':profile['charging_ports_by_station'],'fleet':profile['fleet']}}},sim=sim)
    need(old_result['completed_requests']==1 and old_result['unserved_requests']==0,'Historical numerical validator mismatch')
    rec={'kind':'R18.13B_COMPLETED_TECHNICAL_FIXTURE','validation_only':True,'fixture_completed':True,'experimental_completion':False,'simulation_authorised':False,'archive_id':RUN_ID,'identity':identity,'archive_checksums':manifest(folder)}
    durable=extracted(runner_raw,'durable',dict(os=os,tempfile=__import__('tempfile'),json=json,Path=Path))
    rp=case/'validation_receipt.json';durable(rp,rec);need(read(rp)==rec,'Receipt roundtrip mismatch')
    result=validate(folder,rec,identity,profile)
    import copy
    controls=[]
    for key,value,label in [('experimental_completion',True,'false experiment completion'),('simulation_authorised',True,'unauthorised experiment'),('fixture_completed',False,'incomplete fixture')]:
        bad=copy.deepcopy(rec);bad[key]=value;controls.append(reject(lambda:validate(folder,bad,identity,profile),label))
    bad=copy.deepcopy(rec);bad['identity']['network_id']='UTP';controls.append(reject(lambda:validate(folder,bad,identity,profile),'wrong network'))
    bad=copy.deepcopy(rec);bad['identity']['profile_sha256']='0'*64;controls.append(reject(lambda:validate(folder,bad,identity,profile),'wrong profile'))
    bad=copy.deepcopy(rec);bad['archive_checksums']['../foreign']='0'*64;controls.append(reject(lambda:validate(folder,bad,identity,profile),'foreign path'))
    controls.append(reject(lambda:durable(rp,rec),'duplicate receipt'))
    path=folder/'run_summary.csv';original=path.read_bytes()
    try:
        path.write_bytes(original+b' ');controls.append(reject(lambda:validate(folder,rec,identity,profile),'changed archive bytes'))
    finally:path.write_bytes(original)
    path=folder/'headless_status.json';original=path.read_bytes()
    try:
        obj=read(path);obj['status']='failed';path.write_text(json.dumps(obj));bad=copy.deepcopy(rec);bad['archive_checksums']=manifest(folder)
        controls.append(reject(lambda:validate(folder,bad,identity,profile),'rehash failed status'))
    finally:path.write_bytes(original)
    need(validate(folder,rec,identity,profile)==result,'Restoration mismatch')
    result.update(identity=identity,archive_files=len(rec['archive_checksums']),archive_checksums=rec['archive_checksums'],receipt_sha256=digest(rp),negative_controls=controls)
    (case/'fixture_report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')

def run_case(sim,profile,s,c,a,raw,runner_raw,validator_raw,case,identity):
    need(sys.platform.startswith('linux'),'Linux isolated fixture required')
    need(not case.exists(),'Case already exists');case.mkdir()
    proc=mp.get_context('fork').Process(target=child,args=(sim,profile,s,c,a,raw,runner_raw,validator_raw,case,identity))
    proc.start();proc.join(120)
    if proc.is_alive():
        proc.terminate();proc.join(10)
        if proc.is_alive():proc.kill();proc.join(10)
        need(not proc.is_alive(),'Fixture child did not terminate')
        raise RuntimeError('Fixture child wall timeout')
    need(proc.exitcode==0,'Fixture child failed: '+str((s,c,a,proc.exitcode)))
    return read(case/'fixture_report.json')
