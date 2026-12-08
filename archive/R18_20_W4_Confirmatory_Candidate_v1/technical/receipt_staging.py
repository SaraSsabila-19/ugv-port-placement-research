"""Test original output staging + durable receipt publication, never a campaign receipt."""
import ast, collections, copy, csv, hashlib, json, os, shutil, tempfile
from pathlib import Path
from types import SimpleNamespace

FILES={'vehicle_matrix.csv','request_results.csv','vehicle_results.csv','assignment_events.csv','charging_events.csv','run_summary.csv','fleet_log.csv','velocity_log.csv','canonical_requests.csv','canonical_requests.sha256','run_settings.json','backend_source.py','requirements-freeze.txt'}
CSV_EMPTY={'request_results.csv','vehicle_results.csv','assignment_events.csv','charging_events.csv','run_summary.csv','fleet_log.csv','velocity_log.csv'}

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def sha(data): return hashlib.sha256(data).hexdigest()
def digest(p): return sha(p.read_bytes())
def read(p): return json.loads(p.read_bytes())
def rows(p):
    with p.open(newline='',encoding='utf-8') as f: return list(csv.DictReader(f))

def extracted(raw,name,ns):
    node=next(n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name==name)
    local={};exec(compile(ast.Module(body=[node],type_ignores=[]),'<frozen '+name+'>','exec'),ns,local)
    return local[name]

def manifest(folder):
    need(folder.is_dir() and not folder.is_symlink(),'Invalid archive directory')
    need(all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),'Nonregular archive member')
    need({p.name for p in folder.iterdir()}==FILES,'Unexpected or missing archive member')
    return {n:digest(folder/n) for n in sorted(FILES)}

def validate(folder,receipt,expected,profile,fleet,request):
    need(receipt['kind']=='R18.13_STAGING_ONLY' and receipt['validation_only'] is True and receipt['simulation_authorised'] is False and receipt['completed'] is False,'Invalid validation-only receipt status')
    need(receipt['identity']==expected and receipt['archive_id']==folder.name,'Receipt identity mismatch')
    need(receipt['archive_checksums']==manifest(folder),'Archive checksum mismatch')
    s=read(folder/'run_settings.json')
    need(s['network_validation']==expected and s['run_id']==folder.name,'Persisted metadata mismatch')
    need(s['algorithm']==expected['algorithm'] and s['trial_index']==0 and s['scenario_config']['requests']==1 and s['scenario_config']['vehicles']==12 and s['scenario_config']['initial_soc_range']==[.25,.25],'Fixture settings mismatch')
    for key,source in [('road_graph','graph'),('hotspots','hotspots'),('depot_registry','registry')]:
        need(s['input_files'][key]['sha256']==profile[source]['sha256'],'Input fingerprint mismatch: '+key)
    need(s['backend_source']['sha256']==expected['guarded_app_sha256']==digest(folder/'backend_source.py'),'Backend snapshot mismatch')
    need(s['environment']['package_snapshot']['sha256']==digest(folder/'requirements-freeze.txt'),'Package snapshot mismatch')
    need(s['research_initial_vehicle_depots']==profile['initial_vehicle_home_ids'] and s['research_configuration']['charging_ports_by_station']==profile['charging_ports_by_station'],'Placement mismatch')
    need(s['initial_fleet']==[{'vehicle_id':m.id,'node':m.node,'soc_Wh':2250.,'home_depot_id':m.home_depot_id,'home_depot_node':m.home_depot_node} for m in fleet.values()],'Initial fleet mismatch')
    w=rows(folder/'canonical_requests.csv');need(w==[{k:str(v) for k,v in request._asdict().items()}],'Canonical request mismatch')
    wh=digest(folder/'canonical_requests.csv');need(s['canonical_workload']=={'filename':'canonical_requests.csv','sha256':wh,'request_count':1},'Workload metadata mismatch')
    need((folder/'canonical_requests.sha256').read_text()==wh+'  canonical_requests.csv\n','Workload hash file mismatch')
    need(all(not rows(folder/n) for n in CSV_EMPTY),'Staging must not contain outcomes')
    need(len(rows(folder/'vehicle_matrix.csv'))==12,'Vehicle matrix mismatch')
    return wh

def reject(call,label):
    try: call()
    except (RuntimeError,FileExistsError):return label
    raise RuntimeError('Negative control accepted: '+label)

def stage(ns,raw,runner_raw,profile,settings,fleet,request,identity):
    # Writer retains original logic; only __file__ is scoped to a temporary root.
    with tempfile.TemporaryDirectory(prefix='r18_13_stage_') as temp:
        root=Path(temp);g=dict(ns);g['__file__']=str(root/'app.py')
        writer=extracted(raw,'prepare_run_output_files',g)
        durable=extracted(runner_raw,'durable',dict(os=os,tempfile=tempfile,json=json,Path=Path))
        aid='R18.13-STAGING-ONLY';folder=root/'results'/aid
        writer(aid,fleet,[request],run_settings=settings)
        r={'kind':'R18.13_STAGING_ONLY','validation_only':True,'simulation_authorised':False,'completed':False,'identity':identity,'archive_id':aid,'archive_checksums':manifest(folder)}
        rp=root/'validation_receipt.json';durable(rp,r);need(read(rp)==r,'Receipt round trip mismatch')
        def check(rec=r):return validate(folder,rec,identity,profile,fleet,request)
        wh=check();neg=[]
        neg.append(reject(lambda:writer(aid,fleet,[request],run_settings=settings),'duplicate archive'))
        neg.append(reject(lambda:durable(rp,r),'duplicate receipt'))
        for label,key,value in [('foreign network','network_id','UTP'),('wrong profile','profile_sha256','0'*64),('wrong algorithm','algorithm','invalid')]:
            bad=copy.deepcopy(r);bad['identity'][key]=value;neg.append(reject(lambda:check(bad),label))
        bad=copy.deepcopy(r);bad['completed']=True;neg.append(reject(lambda:check(bad),'false completion'))
        bad=copy.deepcopy(r);bad['archive_checksums']['../foreign']='0'*64;neg.append(reject(lambda:check(bad),'foreign manifest path'))
        path=folder/'run_settings.json';original=path.read_bytes();path.write_bytes(original+b' ')
        neg.append(reject(check,'tampered archive bytes'));path.write_bytes(original)
        original_settings=read(path);bad_settings=copy.deepcopy(original_settings);bad_settings['network_validation']['network_id']='UTP';path.write_text(json.dumps(bad_settings))
        bad=copy.deepcopy(r);bad['archive_checksums']=manifest(folder);neg.append(reject(lambda:check(bad),'rehash wrong persisted network'));path.write_bytes(original)
        extra=folder/'unexpected.txt';extra.write_text('test');neg.append(reject(check,'unexpected archive member'));extra.unlink()
        need(check()==wh and read(rp)==r,'Restored archive validation failed')
        return {'identity':identity,'archive_files':len(FILES),'canonical_sha256':wh,'receipt_sha256':digest(rp),'archive_checksums':r['archive_checksums'],'negative_controls':neg,'validation_only':True,'completed':False}

def live_stage(sim,profile,scenario,cell,algorithm,raw,runner_raw,profile_hash,wiring_hash):
    identity={'network_id':'UM','routing_mode':'directed','scenario':scenario,'cell':cell,'algorithm':algorithm,'profile_sha256':profile_hash,'baseline_id':profile['baseline_id'],'approval_id':'R18.9-APPROVAL-20261204','guarded_app_sha256':sim.BACKEND_SOURCE_INFO['sha256'],'wiring_script_sha256':wiring_hash,'receipt_staging_sha256':digest(Path(__file__)),'receipt_checker_sha256':digest(Path(__file__).with_name('check_receipt_staging.py')),'validation_only':True,'simulation_authorised':False}
    settings=sim.build_run_settings('S4',algorithm,0,seed=101)
    settings['scenario_config']={**settings['scenario_config'],'requests':1}
    settings['network_validation']=identity
    fleet={i:SimpleNamespace(id=i,node=int(r['node']),soc_Wh=2250.,home_depot_id=r['parking_id'],home_depot_node=int(r['node'])) for i,r in enumerate(sim.get_depot_allocation(12),1)}
    request=sim.CanonicalRequest(1,475484761,5738067756,0.,int(sim.MAX_WAIT_S))
    return stage(vars(sim),raw,runner_raw,profile,settings,fleet,request,identity)
