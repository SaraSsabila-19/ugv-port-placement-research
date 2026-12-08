"""Offline staging test using fingerprinted source and synthetic application state."""
import ast, csv, hashlib, json, os, shutil, zipfile
from pathlib import Path
from collections import namedtuple
from types import SimpleNamespace
from receipt_staging import stage, sha, extracted
HERE=Path(__file__).resolve().parent

def run(kit,review):
    with zipfile.ZipFile(kit) as z: raw=z.read('archived_app.py');runner=z.read('runner.py')
    with zipfile.ZipFile(review) as z: pbytes=z.read('protocol.json')
    assert sha(pbytes)=='df591ebef07718f3b28ebe98dbea5b08d8dc6fd225dea18ca7e6d1582c8eb507'
    p=json.loads(pbytes);assert sha(raw)==p['fingerprints']['nominal/app.py'];assert sha(runner)==p['fingerprints']['runner.py']
    names={'VEHICLE_MATRIX_FIELDS','REQUEST_RESULT_FIELDS','VEHICLE_RESULT_FIELDS','ASSIGNMENT_EVENT_FIELDS','CHARGING_EVENT_FIELDS','RUN_SUMMARY_FIELDS','FLEET_LOG_FIELDS','VELOCITY_LOG_FIELDS'}
    ns=dict(os=os,shutil=shutil,csv=csv,json=json,hashlib=hashlib,CanonicalRequest=namedtuple('CanonicalRequest','request_id pickup_node drop_node arrival_time_s max_wait_s'))
    for n in ast.parse(raw).body:
        if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in names: ns[n.targets[0].id]=ast.literal_eval(n.value)
    assert names<=ns.keys();ns['vehicle_label']=extracted(raw,'vehicle_label',ns)
    ns['BACKEND_SOURCE_BYTES']=raw;ns['PACKAGE_SNAPSHOT_BYTES']=b'fixture-only\n';ns['BACKEND_SOURCE_INFO']={'snapshot_filename':'backend_source.py','sha256':sha(raw)};ns['PACKAGE_SNAPSHOT_INFO']={'filename':'requirements-freeze.txt','sha256':sha(ns['PACKAGE_SNAPSHOT_BYTES'])}
    results=[]
    for path in sorted((HERE/'R18_9_isolated_integration_v1/baseline/profiles').glob('*.json')):
        profile=json.loads(path.read_text());ph=sha(json.dumps(profile,sort_keys=True,separators=(',',':')).encode())
        fleet={i:SimpleNamespace(id=i,node=100+i,soc_Wh=2250.,home_depot_id=h,home_depot_node=100+i) for i,h in enumerate(profile['initial_vehicle_home_ids'],1)}
        for a in ('greedy','hungarian'):
            identity={'network_id':'UM','routing_mode':'directed','scenario':profile['scenario'],'cell':profile['cell'],'algorithm':a,'profile_sha256':ph,'guarded_app_sha256':sha(raw),'validation_only':True,'simulation_authorised':False}
            settings=dict(network_validation=identity,algorithm=a,trial_index=0,scenario_config={'vehicles':12,'requests':1,'initial_soc_range':[.25,.25]},input_files={k:{'sha256':profile[v]['sha256']} for k,v in [('road_graph','graph'),('hotspots','hotspots'),('depot_registry','registry')]},backend_source=ns['BACKEND_SOURCE_INFO'],environment={'package_snapshot':ns['PACKAGE_SNAPSHOT_INFO']},research_initial_vehicle_depots=profile['initial_vehicle_home_ids'],research_configuration={'charging_ports_by_station':profile['charging_ports_by_station']})
            results.append(stage(ns,raw,runner,profile,settings,fleet,ns['CanonicalRequest'](1,475484761,5738067756,0.,480),identity))
    assert len(results)==24 and all(len(x['negative_controls'])==10 for x in results)
    return {'status':'OFFLINE_SYNTHETIC_STAGING_PASS','frozen_app_sha256':sha(raw),'frozen_runner_sha256':sha(runner),'staging_fixtures':len(results),'negative_controls':sum(len(x['negative_controls']) for x in results),'live_app_imported':False,'experimental_simulations_executed':0,'production_runner_executed':False}

if __name__=='__main__':
    import sys
    print(json.dumps(run(*sys.argv[1:]),indent=2))
