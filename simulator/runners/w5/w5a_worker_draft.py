#!/usr/bin/env python3
"""W5.05B: guarded W5A job preparation and actual reset-prefix audit.
No headless execution, live reset, engine step, approval or terminal archive.
"""
import argparse
import ast
import copy
import csv
import hashlib
import importlib.util
import io
import itertools
import json
import logging
import math
import os
import platform
import shutil
import sys
from collections import Counter
from pathlib import Path

CONTRACT = '6e54d2dcab2611e2fe7962e39c86aab04a457298bdd53ac5643ef030516c55e2'
AUDIT = '430a6b5e8f7679b3bb5ca99fde915ea0b96f159a2568264515b8c04a7c8c1fe3'
PLAN = '21af11e4d116635a03c8d0c179ee2edc88faacd0bea6ac4753a423b48e87e3c7'
PREFLIGHT = '35474116443d7981bd93931f5a737a881d4d77ed681616f09a930a71cd353900'
MANIFEST = 'a966a74b2938251cca4738770808bebc83ed82f70e1e8e965040812a0080576a'
RAW = '2bd9209e6c71249d45aef4984566b5df9c2756ced7882990eb08fbc2a4842705'
GUARDED = '86b01604443978687e8b4f01c4643f8239635cd529b3dd98d0c4ede051711f62'
REQ = '01c6f428bf006f18b6d2658abb7c4cea94439540423d2360396f1508ac39be4d'
ROLES = {'UTP':['P02','P08','P16'], 'UM':['UM:P05','UM:P02','UM:P01']}
FLEETS = {'F0':[4,4,4], 'Fplus':[2,4,6], 'Fminus':[6,4,2]}
PORTS = {'P0':[2,2,2], 'Pplus':[1,2,3], 'Pminus':[3,2,1]}
REGIMES = {'reference':(150,.25), 'high_soc_demand':(200,.75)}
SHAPES = {'UTP':(474,718,False,73), 'UM':(331,717,True,179)}
BLOCK = 'W5A execution blocked: controller, terminal validator, benchmark and separate release approval required'

def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def digest(data): return hashlib.sha256(data).hexdigest()
def sha(path): return digest(Path(path).read_bytes())
def canon(value): return json.dumps(value, sort_keys=True, separators=(',',':'), allow_nan=False).encode()
def read(path): return json.loads(Path(path).read_bytes())
def write(path, obj):
    with Path(path).open('xb') as f: f.write(canon(obj)+b'\n')

def seed(n,i):
    return int.from_bytes(hashlib.sha256(f'UGV-W5A-PILOT-V1|{n}|{i}'.encode()).digest()[:8],'big') & ((1<<63)-1)

def expected_jobs():
    for k,(n,i,r,f,p) in enumerate(itertools.product(ROLES,range(4),REGIMES,FLEETS,PORTS)):
        count,soc=REGIMES[r]
        yield dict(id=f'W5A-{k:04d}',network=n,scenario='nominal',algorithm='greedy',model='E0',seed_index=i,seed=seed(n,i),regime=r,requests=count,soc=soc,fleet_id=f,port_id=p,fleet=FLEETS[f],ports=PORTS[p],roles=ROLES[n],pilot_only=True,execution_authorised=False)

def validate_contract(c):
    exact={'schema_version':1,'status':'W5A_DRAFT_EXECUTION_BLOCKED','job_count':144,'network_count':2,'distinct_seed_count':8,'canonical_workload_count':16,'pilot_only':True,'pilot_excluded_from_inference':True,'pilot_execution_authorised':False,'confirmatory_execution_authorised':False,'pilot_simulations_executed':0,'confirmatory_simulations_executed':0,'validation_test_executions_passed':86,'candidate_manifest_sha256':MANIFEST,'original_app_sha256':RAW,'pilot_design_sha256':PLAN,'max_sim_s':14400,'disk_reserve_bytes':5435817984,'timeout_wall_s':None,'resource_benchmark_completed':False,'worker_implemented':False,'controller_implemented':False,'endpoint_validator_implemented':False}
    need(all(type(c.get(k)) is type(v) and c[k]==v for k,v in exact.items()),'Draft scope or identity drift')
    expected=list(expected_jobs()); bindings=c['job_bindings']
    need(len(bindings)==144 and [canon(b['job']) for b in bindings]==[canon(j) for j in expected],'W5 job identity/order drift')
    groups={}; paths=set()
    for b in bindings:
        j=b['job']; key=(j['network'],j['seed_index'],j['regime']); p=Path(b['canonical_workload']); h=b['canonical_sha256']
        need(p.is_absolute() and p.name==f"{j['seed_index']}_{j['regime']}.csv" and p.parent.name=='canonical_workloads' and p.parent.parent.name==j['network'],'Canonical path identity')
        need(isinstance(h,str) and len(h)==64 and all(x in '0123456789abcdef' for x in h),'Invalid hash')
        need(groups.setdefault(key,(str(p),h))==(str(p),h),'Matched workload drift'); paths.add(str(p))
    need(len(groups)==len(paths)==len({v[1] for v in groups.values()})==16,'Canonical uniqueness')
    need(len({j['seed'] for j in expected})==8,'Seed collision')
    return bindings

def read_contract(path):
    need(sha(path)==CONTRACT,'Contract fingerprint mismatch'); c=read(path);validate_contract(c);return c

def reject(fn,label):
    try: fn()
    except RuntimeError: return label
    raise RuntimeError('Negative control accepted: '+label)

def contract_controls(c):
    results=[]
    for label, mutate in [('missing_job',lambda d:d['job_bindings'].pop()),('wrong_seed',lambda d:d['job_bindings'][0]['job'].__setitem__('seed',0)),('wrong_soc',lambda d:d['job_bindings'][0]['job'].__setitem__('soc',.75)),('wrong_ports',lambda d:d['job_bindings'][0]['job'].__setitem__('ports',[1,2,3])),('changed_workload',lambda d:d['job_bindings'][0].__setitem__('canonical_sha256','0'*64)),('authorised_draft',lambda d:d.__setitem__('pilot_execution_authorised',True)),('confirmatory_scope',lambda d:d.__setitem__('confirmatory_execution_authorised',True))]:
        bad=copy.deepcopy(c);mutate(bad);results.append(reject(lambda:validate_contract(bad),label))
    return results

def reset_prefix(source):
    """Compile only the exact preparation prefix of frozen reset_run_state.
    Stop at its output call; replace output with an in-memory capture. No
    state-commit statements are compiled into this function.
    """
    tree=ast.parse(source)
    matches=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='reset_run_state']
    need(len(matches)==1,'Frozen reset definition mismatch'); node=matches[0]
    cut=[i for i,s in enumerate(node.body) if isinstance(s,ast.Assign) and len(s.targets)==1 and isinstance(s.targets[0],ast.Name) and s.targets[0].id=='prepared_csv_paths' and isinstance(s.value,ast.Call) and isinstance(s.value.func,ast.Name) and s.value.func.id=='prepare_run_output_files']
    need(len(cut)==1,'Output boundary not unique');i=cut[0]
    need(ast.unparse(node.body[i].value)== 'prepare_run_output_files(prepared_run_id, prepared_movers, prepared_trial, run_settings=build_run_settings(selected_scenario, new_algo, selected_trial_index, seed=seed))','Unexpected output boundary')
    need(len(node.body)>i+1 and isinstance(node.body[i+1],ast.If),'Unexpected reset commit boundary')
    node.body=node.body[:i+1]+[ast.Return(value=ast.Name(id='prepared_csv_paths',ctx=ast.Load()))]
    return compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'<W5 frozen reset preparation prefix>','exec')

def run(*args,**kwargs):
    raise RuntimeError(BLOCK)

def check_local(c, kit, candidate, w2, um, out):
    need(sys.dont_write_bytecode and not sys.flags.optimize and platform.python_version()=='3.14.4','Use pinned Python 3.14.4 -B without -O')
    need(sha(kit/'w5_preflight.py')==PREFLIGHT,'Preflight source fingerprint mismatch')
    need(sha(kit/'PILOT_PLAN_DRAFT.json')==PLAN,'Pilot design fingerprint mismatch')
    need(sha(candidate/'SHA256SUMS.txt')==MANIFEST,'Candidate manifest mismatch')
    need(sha(w2/'nominal/app.py')==RAW,'Original app mismatch')
    for n,h in c['reference_implementation_sha256'].items(): need(sha(candidate/n)==h,'Reference implementation drift: '+n)
    for n,e in c['validation_evidence'].items(): need(sha(e['path'])==e['sha256'],'Validation evidence drift: '+n)
    for path,h in {(b['canonical_workload'],b['canonical_sha256']) for b in c['job_bindings']}:
        need(sha(path)==h,'Bound canonical workload drift: '+path)
    need(not out.exists() and out.parent.is_dir(),'Output must be fresh')
    need(not any(out.is_relative_to(p) for p in (kit,candidate,w2,um)),'Output overlaps frozen inputs')
    need(shutil.disk_usage(out.parent).free>=c['disk_reserve_bytes']+128*1024**2,'Insufficient storage')
    spec=importlib.util.spec_from_file_location('verified_w5_preflight',kit/'w5_preflight.py'); pf=importlib.util.module_from_spec(spec);spec.loader.exec_module(pf)
    plan,off=pf.offline(candidate);need(plan['jobs']==[b['job'] for b in c['job_bindings']],'Plan/contract mismatch')
    pf.env(candidate);protocol,baseline=pf.source_check(candidate,w2,um)
    return pf,protocol,baseline

def prepare_runtime(pf,protocol,baseline,candidate,w2,um,out,n):
    """Same verified initialization routes as W5.02, without the 72-job loop."""
    out.mkdir();logging.disable(logging.INFO);sys.path.insert(0,str(candidate));import production_worker as backend
    if n=='UM':
        j=next(j for j in backend.jobs('technical') if j['scenario']=='nominal')
        sim,_,raw,_,_,_=backend.prepare(um,w2,out,j);work=out/'nominal'
    else:
        sys.path.insert(0,str(w2));import runner,energy_model as em
        need(runner.checked(full=False)==protocol,'W2 runner parity')
        raw=pf.checked_file(w2,'nominal/app.py',protocol['fingerprints']['nominal/app.py']).read_bytes()
        code,_=backend.startup.guarded_source(raw);need(digest(code)==GUARDED,'Guarded UTP code mismatch')
        work=out/'nominal';work.mkdir();(work/'app.py').write_bytes(code)
        for name in ('flexible_depot_policy.py','charging_port_allocator.py','utp_graph.graphml','hotspot_locations.csv'):
            rel='nominal/'+name;shutil.copyfile(pf.checked_file(w2,rel,protocol['fingerprints'][rel]),work/name)
        os.chdir(work);sys.path.insert(0,str(work));sim=runner.load('w5a_guarded_utp',work/'app.py');em.configure_energy(sim,'E0');sim.initialise_benchmark()
    need(digest(raw)==RAW and sha(work/'app.py')==GUARDED,'Runtime source mismatch')
    need(backend.verify_guards(sim,raw)==7,'Execution guards')
    shape=(len(sim.G),sim.G.number_of_edges(),sim.G.is_directed(),len(sim._hotspot_node_weights()))
    need(shape==SHAPES[n],'Network shape mismatch')
    need(sim.ARRIVAL_WINDOW_S==1800 and sim.MAX_WAIT_S==480 and sim.EXPERIMENT_CONFIG['S4']['vehicles']==12,'Operating point mismatch')
    return sim,raw,backend,work

def configure_job(sim,j):
    n=j['network'];roles=j['roles'];homes=[r for r,k in zip(roles,j['fleet']) for _ in range(k)];ports=dict(zip(roles,j['ports']))
    sim.TRIAL_SEEDS=[seed(n,i) for i in range(4)]
    need(sim.TRIAL_SEEDS[j['seed_index']]==j['seed'],'Seed index mismatch')
    sim.CURRENT_SCENARIO='S4';sim.DEPOT_LAYOUT='three';sim.THREE_DEPOT_IDS=tuple(roles);sim.THREE_DEPOT_PROVENANCE='W5A fixed depot roles, technical pilot only'
    sim.EXPERIMENT_CONFIG['S4']={**sim.EXPERIMENT_CONFIG['S4'],'requests':j['requests'],'initial_soc_range':[j['soc'],j['soc']]}
    sim.RESEARCH_CHARGER_PORT_COUNTS=ports.copy();sim.configure_research_depots(roles,homes)
    sim._make_run_id=lambda:j['id']
    need(sim._research_charger_port_mapping()==ports and [r['parking_id'] for r in sim.get_depot_allocation(12)]==homes,'Placement mismatch')
    return homes,ports

def encode_trial(sim,records):
    buf=io.StringIO(newline='');writer=csv.DictWriter(buf,fieldnames=sim.CanonicalRequest._fields);writer.writeheader();writer.writerows(r._asdict() for r in records);return buf.getvalue().encode('utf-8')

def prepare_job(sim,code,binding,contract_hash,worker_hash):
    """Use original fleet/request construction until the output boundary."""
    j=binding['job'];homes,ports=configure_job(sim,j)
    before=(id(sim.RUN),sim.RUN.get('run_id'),id(sim.movers),sim.tick,sim.TRIAL_SEED)
    identity={'job':j,'contract_sha256':contract_hash,'worker_sha256':worker_hash,'original_app_sha256':RAW,'guarded_app_sha256':GUARDED,'network':j['network'],'routing_mode':'directed' if j['network']=='UM' else 'undirected','canonical_sha256':binding['canonical_sha256'],'pilot_only':True,'confirmatory_authorised':False,'execution_authorised':False}
    original_settings=sim.build_run_settings
    def settings(*args,**kwargs):
        s=original_settings(*args,**kwargs);s['network_validation']=identity;return s
    def capture(run_id,fleet,trial,*,run_settings):
        return dict(run_id=run_id, fleet=[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],canonical=encode_trial(sim,trial),settings=run_settings)
    ns=dict(vars(sim));ns['prepare_run_output_files']=capture;ns['build_run_settings']=settings
    exec(code,ns,ns)
    payload=ns['reset_run_state'](j['algorithm'],seed=j['seed'],scenario='S4',trial_index=j['seed_index'])
    need(before==(id(sim.RUN),sim.RUN.get('run_id'),id(sim.movers),sim.tick,sim.TRIAL_SEED),'Active run state changed')
    check_payload(payload,binding,homes,ports,sim,identity)
    return payload,identity

def check_payload(payload,binding,homes,ports,sim,identity):
    j=binding['job'];s=payload['settings'];fleet=payload['fleet'];canonical=payload['canonical']
    need(payload['run_id']==j['id'] and s['network_validation']==identity,'Run identity mismatch')
    need(s['scenario']=='S4' and s['algorithm']==j['algorithm'] and s['trial_index']==j['seed_index'],'Settings identity mismatch')
    seeds=s['configured_seeds'];need(seeds['TRIAL_SEED']==j['seed'],'Settings seed mismatch')
    for key,stream in [('DEMAND_SEED','demand'),('ARRIVAL_SEED','arrival'),('ALGORITHM_SEED','algorithm'),('INITIAL_SOC_SEED','initial_soc')]:need(seeds[key]==sim.derive_trial_seed(j['seed'],stream),'Settings stream mismatch: '+stream)
    config=s['scenario_config'];need(config['requests']==j['requests'] and config['vehicles']==12 and config['initial_soc_range']==[j['soc']]*2,'Settings regime mismatch')
    need(s['research_initial_vehicle_depots']==homes and s['research_active_depots']==j['roles'] and s['research_configuration']['initial_vehicle_parking_ids']==homes and s['research_configuration']['charging_ports_by_station']==ports,'Settings placement mismatch')
    need([m['vehicle_id'] for m in fleet]==list(range(1,13)) and [m['home_depot_id'] for m in fleet]==homes,'Prepared vehicle identity')
    for m,row in zip(fleet,sim.get_depot_allocation(12)):
        need(int(m['node'])==int(m['home_depot_node'])==int(row['node']) and m['soc_Wh']==sim.BATTERY_CAPACITY_WH*j['soc'],'Prepared initial SOC or node mismatch')
    need(s['backend_source']['sha256']==GUARDED and s['environment']['package_snapshot']['sha256']==REQ,'Source/environment metadata mismatch')
    need(s['parameters']['ARRIVAL_WINDOW_S']==1800 and s['parameters']['MAX_WAIT_S']==480,'Demand settings mismatch')
    for k in ('road_graph','hotspots') + (('depot_registry',) if j['network']=='UM' else ()):
        need(s['input_files'][k]==sim.INPUT_FINGERPRINTS[k],'Input metadata mismatch: '+k)
    need(digest(canonical)==binding['canonical_sha256'] and canonical==Path(binding['canonical_workload']).read_bytes(),'Reset-path canonical workload mismatch')
    rows=list(csv.DictReader(io.StringIO(canonical.decode('utf-8'))));need(len(rows)==j['requests'],'Prepared workload row count')

def payload_controls(payload,binding,sim,identity):
    j=binding['job'];homes=[r for r,k in zip(j['roles'],j['fleet']) for _ in range(k)];ports=dict(zip(j['roles'],j['ports']));out=[]
    for label,mutate in [('wrong_prepared_soc',lambda d:d['fleet'][0].__setitem__('soc_Wh',0)),('wrong_prepared_home',lambda d:d['fleet'][0].__setitem__('home_depot_id','invalid')),('wrong_prepared_seed',lambda d:d['settings']['configured_seeds'].__setitem__('TRIAL_SEED',0)),('wrong_prepared_count',lambda d:d['settings']['scenario_config'].__setitem__('requests',1)),('wrong_prepared_ports',lambda d:d['settings']['research_configuration'].__setitem__('charging_ports_by_station',{})),('wrong_prepared_workload',lambda d:d.__setitem__('canonical',b'invalid')),('wrong_run_id',lambda d:d.__setitem__('run_id','invalid'))]:
        bad=copy.deepcopy(payload);mutate(bad);out.append(reject(lambda:check_payload(bad,binding,homes,ports,sim,identity),label))
    return out

def live(args,c):
    kit,candidate,w2,um,out=(getattr(args,k).resolve() for k in ('kit','candidate','w2','um','output'))
    pf,protocol,baseline=check_local(c,kit,candidate,w2,um,out)
    sim,raw,backend,work=prepare_runtime(pf,protocol,baseline,candidate,w2,um,out,args.network)
    code=reset_prefix(raw);guarded_methods={n:getattr(sim.SharedRideEngine,n) for n in ('advance','dispatch','step')};guarded_functions={n:getattr(sim,n) for n in ('run_headless','reset_run_state','reset_to_trial','prepare_run_output_files')}
    records=[];controls=[];worker_hash=sha(Path(__file__).resolve());selected=[b for b in c['job_bindings'] if b['job']['network']==args.network]
    if args.job_id is not None:
        selected=[b for b in selected if b['job']['id']==args.job_id];need(len(selected)==1,'Unknown or wrong-network job')
    for b in selected:
        payload,ident=prepare_job(sim,code,b,CONTRACT,worker_hash)
        if not controls: controls=payload_controls(payload,b,sim,ident)
        j=b['job'];record={'job_id':j['id'],'network':j['network'],'seed':j['seed'],'requests':j['requests'],'initial_soc_Wh':payload['fleet'][0]['soc_Wh'],'fleet':j['fleet'],'ports':j['ports'],'canonical_sha256':digest(payload['canonical']),'prepared_fleet':payload['fleet'],'settings_sha256':digest(canon(payload['settings'])),'execution_authorised':False}
        if args.job_id is not None:
            (out/'canonical_expected.csv').write_bytes(payload['canonical']);write(out/'prepared_settings.json',payload['settings']);write(out/'prepared_fleet.json',payload['fleet'])
        records.append(record);print('PASS',j['id'],j['requests'],record['initial_soc_Wh'],flush=True)
    need(all(getattr(sim,n) is f for n,f in guarded_functions.items()) and all(getattr(sim.SharedRideEngine,n) is f for n,f in guarded_methods.items()),'Guard definitions changed')
    need(backend.verify_guards(sim,raw)==7,'Execution guards');need(not (work/'results').exists(),'Unexpected simulator results')
    pf.source_check(candidate,w2,um);pf.candidate_files(candidate)
    need(sha(args.contract)==CONTRACT and sha(kit/'w5_preflight.py')==PREFLIGHT,'Contract/preflight drift')
    report={'status':'W5A_WORKER_PREPARATION_PASS_EXECUTION_BLOCKED','network':args.network,'worker_sha256':worker_hash,'contract_sha256':CONTRACT,'jobs_prepared':len(records),'distinct_workloads':len({r['canonical_sha256'] for r in records}),'payload_negative_controls':controls,'contract_negative_controls':contract_controls(c),'records':records,'pilot_simulations_executed':0,'engine_steps_executed':0,'execution_authorised':False,'terminal_validator_implemented':False}
    write(out/'worker_preparation_report.json',report);print(report['status'],args.network,len(records),len(controls),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--contract',type=Path,required=True);p.add_argument('--source-audit',type=Path);p.add_argument('--offline',action='store_true');p.add_argument('--network',choices=ROLES);p.add_argument('--job-id');
    for k in ('kit','candidate','w2','um','output'):p.add_argument('--'+k,type=Path)
    args=p.parse_args();args.contract=args.contract.resolve();c=read_contract(args.contract)
    if args.offline:
        need(args.source_audit is not None and sha(args.source_audit)==AUDIT,'Source audit mismatch');source=args.source_audit.read_text().split('===== APP: reset_run_state =====\n',1)[1].split('===== APP: reset_to_trial =====',1)[0];reset_prefix(source)
        print(json.dumps({'status':'OFFLINE_CONTRACT_AND_RESET_PREFIX_PASS','jobs':144,'workloads':16,'negative_controls':contract_controls(c)+[reject(run,'execution_blocked')],'runtime_tests_executed':0},indent=2));return
    need(all(getattr(args,k) is not None for k in ('network','kit','candidate','w2','um','output')),'Missing live arguments')
    live(args,c)
if __name__=='__main__':main()
