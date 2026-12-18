"""Offline preparation ONLY. Never calls or restores a simulator execution entry point.
Requires the verified STEP02 update in Downloads and frozen local source tree.
Creates isolated draft payload/workload evidence, not an approved release.
"""
import argparse, ast, csv, hashlib, io, json, logging, math, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
from collections import Counter

UPDATE_SHA='de39a03c413172f92c49b6e15e3d0048cdf8d274e1899411d3002595a323700a'
W5_SHA='542438ca67a601935f9f7072b1a88e448e0fc218840168a73417eac3ab7324be'
T1D_SHA='20aa73409df4577b5b3e85d710b2d9b62035ae17ef8ae5e1bdde07b242c7eef7'
RAW_SHA='2bd9209e6c71249d45aef4984566b5df9c2756ced7882990eb08fbc2a4842705'
W2_SHA='df591ebef07718f3b28ebe98dbea5b08d8dc6fd225dea18ca7e6d1582c8eb507'
GUARDS={'run_headless','headless_main','on_start','reset_to_trial','reset_run_state','prepare_run_output_files','run_experiment_batch','scheduler_loop','_v2_scheduler_step_atomic','ensure_scheduler_running','start_experiment_batch'}
METHODS={'step','advance','dispatch'}

def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def checked(p,h):
    p=Path(p);need(p.is_file() and not p.is_symlink() and sha(p)==h,'Source drift: '+str(p));return p

def check_manifest(root):
    root=Path(root).resolve();n=0;seen=set()
    for line in (root/'SHA256SUMS.txt').read_text().splitlines():
        h,rel=line.split(None,1);p=root/rel;need(p.resolve().is_relative_to(root) and p.resolve() not in seen,'Unsafe/duplicate member');checked(p,h);seen.add(p.resolve());n+=1
    return n

def check_guards(raw):
    t=ast.parse(raw); found=set()
    for n in t.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in GUARDS:
            need(isinstance(n.body[0],ast.Raise) and 'validation only: execution blocked' in ast.unparse(n.body[0]),'Guard absent '+n.name);found.add(n.name)
        if isinstance(n,ast.ClassDef) and n.name=='SharedRideEngine':
            for m in n.body:
                if isinstance(m,ast.FunctionDef) and m.name in METHODS:
                    need(isinstance(m.body[0],ast.Raise) and 'validation only: execution blocked' in ast.unparse(m.body[0]),'Guard absent '+m.name);found.add('SharedRideEngine.'+m.name)
    need(found==GUARDS|{'SharedRideEngine.'+m for m in METHODS},'Guard target set');return len(found)

def prefix_code(raw):
    """Exact original preparation prefix, cut before state commit. Never bind to simulator."""
    t=ast.parse(raw);matches=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='reset_run_state'];need(len(matches)==1,'Reset source');n=matches[0];cut=[i for i,s in enumerate(n.body) if isinstance(s,ast.Assign) and len(s.targets)==1 and isinstance(s.targets[0],ast.Name) and s.targets[0].id=='prepared_csv_paths' and isinstance(s.value,ast.Call) and isinstance(s.value.func,ast.Name) and s.value.func.id=='prepare_run_output_files'];need(len(cut)==1,'Reset output boundary');i=cut[0];need(ast.unparse(n.body[i].value)=='prepare_run_output_files(prepared_run_id, prepared_movers, prepared_trial, run_settings=build_run_settings(selected_scenario, new_algo, selected_trial_index, seed=seed))' and isinstance(n.body[i+1],ast.If),'Reset boundary changed');n.body=n.body[:i+1]+[ast.Return(value=ast.Name(id='prepared_csv_paths',ctx=ast.Load()))];return compile(ast.fix_missing_locations(ast.Module(body=[n],type_ignores=[])),'<isolated preparation prefix>','exec')

def encode(sim,records):
    b=io.StringIO(newline='');w=csv.DictWriter(b,fieldnames=sim.CanonicalRequest._fields);w.writeheader();w.writerows(r._asdict() for r in records);return b.getvalue().encode()

def ensure_canonical(sim,job):
    from w9_binding_audit import canonical
    sd=job['seed'];kwargs={'demand_seed':sim.derive_trial_seed(sd,'demand'),'arrival_seed':sim.derive_trial_seed(sd,'arrival')}
    od,recs=sim.prepare_canonical_trial(150,**kwargs);od2,recs2=sim.prepare_canonical_trial(150,**kwargs);b=encode(sim,recs);need(od==od2 and b==encode(sim,recs2),'Canonical nondeterminism');h=canonical(b)
    g=sim.ROUTING_G if job['network']=='UTP' else sim.G
    need(g.is_directed(),'Operational graph not directed');comps={u:i for i,c in enumerate(sim.nx.strongly_connected_components(g)) for u in c}
    for u,v in od:
        need(u in comps and v in comps and (comps[u]==comps[v] or sim.nx.has_path(g,u,v)),'Unreachable OD pair')
    return b,h

def prepare_payload(sim,raw,j,b,return_capture=False):
    sd=j['seed'];soc=j['soc_milli']/1000;roles=j['roles'];homes=[r for r,k in zip(roles,j['fleet']) for _ in range(k)];ports=dict(zip(roles,j['ports']));need(len(homes)==12 and sum(ports.values())==j['total_ports'] and 6<=j['total_ports']<=12,'Invalid allocation')
    sim.TRIAL_SEEDS=[sd];sim.CURRENT_SCENARIO='S4';sim.DEPOT_LAYOUT='three';sim.THREE_DEPOT_IDS=tuple(roles);sim.THREE_DEPOT_PROVENANCE='W5 release-bound allocation; registered seed index recorded in network_validation';sim.EXPERIMENT_CONFIG['S4']={**sim.EXPERIMENT_CONFIG['S4'],'requests':150,'initial_soc_range':[soc,soc]};sim.RESEARCH_CHARGER_PORT_COUNTS=ports.copy();sim.configure_research_depots(roles,homes);sim._make_run_id=lambda:j['job_id']
    need(sim._research_charger_port_mapping()==ports and [x['parking_id'] for x in sim.get_depot_allocation(12)]==homes,'Allocation drift')
    before=(id(sim.RUN),sim.RUN.get('run_id'),id(sim.movers),sim.tick,sim.TRIAL_SEED,id(sim._SHARED_RIDE_ENGINE));guard=sim.reset_run_state
    def capture(run_id,fleet,trial,*,run_settings):return {'run_id':run_id,'fleet':[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],'canonical':encode(sim,trial),'settings':run_settings}
    ns=dict(vars(sim));ns['prepare_run_output_files']=capture;exec(prefix_code(raw),ns,ns);payload=ns['reset_run_state']('greedy',seed=sd,scenario='S4',trial_index=0)
    need(before==(id(sim.RUN),sim.RUN.get('run_id'),id(sim.movers),sim.tick,sim.TRIAL_SEED,id(sim._SHARED_RIDE_ENGINE)) and sim.reset_run_state is guard,'Live run state changed');s=payload['settings'];need(payload['canonical']==b and payload['run_id']==j['job_id'] and s['configured_seeds']['TRIAL_SEED']==sd and s['scenario']=='S4' and s['trial_index']==0 and s['scenario_config']['initial_soc_range']==[soc,soc] and s['research_configuration']['charging_ports_by_station']==ports and s['research_initial_vehicle_depots']==homes and s['parameters']['UGV_C_RR']==({'E0':.012,'ESOGU':.02823}[j['model']]),'Prepared payload mismatch');need([v['home_depot_id'] for v in payload['fleet']]==homes and all(math.isclose(v['soc_Wh'],9000*soc,abs_tol=1e-9) for v in payload['fleet']),'Prepared fleet mismatch')
    record = {'job_id':j['job_id'],'network':j['network'],'model':j['model'],'scenario':j['scenario'],'seed':sd,'canonical_sha256':hashlib.sha256(b).hexdigest(),'ports':ports,'soc_milli':j['soc_milli'],'fleet_sha256':hashlib.sha256(json.dumps(payload['fleet'],sort_keys=True).encode()).hexdigest(),'parameter_c_rr':s['parameters']['UGV_C_RR'],'run_state_unchanged':True}
    return (record,payload) if return_capture else record

def evidence_path(path):
    p=Path(path);old=Path('/home/sara');base=Path(os.environ.get('W9_EVIDENCE_ROOT',str(Path.home()))).resolve()
    return base/p.relative_to(old) if p.is_absolute() and p.is_relative_to(old) else p

def paths():
    dl=evidence_path('/home/sara/Downloads');w5=checked(dl/'W5_10_release_JUaiA7/W5_MAIN_RELEASE.json',W5_SHA);return dl,{k:str(evidence_path(v)) if isinstance(v,str) else v for k,v in read(w5)['paths'].items()}

def initialise(root,case,net,sc,model,override=True):
    dl,paths0=paths();candidate=Path(paths0['candidate']);w2=Path(paths0['w2']);um=Path(paths0['um']);checked(w2/'protocol.json',W2_SHA);checked(candidate/'SHA256SUMS.txt','a966a74b2938251cca4738770808bebc83ed82f70e1e8e965040812a0080576a');check_manifest(candidate)
    sys.path.insert(0,str(root/'code'));from w9_runtime_adapter import configure_energy
    sys.path.insert(0,str(w2));import runner,energy_model as em
    protocol=runner.checked(full=False);raw=checked(w2/sc/'app.py',RAW_SHA).read_bytes();sys.path.insert(0,str(candidate/'technical'));import check_directed_startup as startup
    if net=='UM':
        pp,base,original,guarded,guards=startup.static(um,w2);need(pp==protocol and original==raw,'Native UM startup binding');graph_raw=startup.verified_bytes(um,base['original_source']['graph']);reg_raw=startup.verified_bytes(um,base['original_source']['registry']);g0=startup.load_graph(graph_raw);registry=startup.depots(reg_raw,g0,startup.strict_json((startup.R/'baseline/SOURCE_BASELINE.json').read_bytes()));catalog=[{'parking_id':r['network_depot_id'],'node':int(r['node']),'parking':[float(r['lat']),float(r['lon'])],'snap_distance_m':float(r['source_snap_distance_m'])} for r in registry if r['eligible']];hot=startup.verified_bytes(startup.R/'baseline',base['candidate_inputs'][sc]);graph_name='UM_road_graph.graphml';source=root/'code/backend_source_w9_um_candidate.py'
    else:
        graph_name='utp_graph.graphml';graph_raw=checked(w2/sc/graph_name,protocol['fingerprints'][sc+'/'+graph_name]).read_bytes();hot=checked(w2/sc/'hotspot_locations.csv',protocol['fingerprints'][sc+'/hotspot_locations.csv']).read_bytes();source=root/'code/backend_source_w9_candidate.py'
    guard_count=check_guards(source.read_bytes());case.mkdir();work=case/sc;work.mkdir();(work/'app.py').write_bytes(source.read_bytes());(work/graph_name).write_bytes(graph_raw);(work/'hotspot_locations.csv').write_bytes(hot)
    for n in ('flexible_depot_policy.py','charging_port_allocator.py'):shutil.copyfile(checked(w2/sc/n,protocol['fingerprints'][sc+'/'+n]),work/n)
    logging.disable(logging.INFO);os.environ['V2_ROUTING_MODE']='directed';os.chdir(work);sys.path.insert(0,str(work));sim=runner.load('w9_guarded_preparation',work/'app.py');em.configure_energy(sim,'E0')
    if net=='UM':
        exec(startup.boundary.selected_functions(raw),vars(sim));sim.GRAPH_PATH=str(work/graph_name);sim.PARKING_REGISTRY=[dict(parking_id=r['parking_id'],lat=r['parking'][0],lon=r['parking'][1]) for r in catalog]
        def directed_load():
            need(sha(Path(sim.GRAPH_PATH))==base['original_source']['graph']['sha256'],'Graph binding')
            if sim.G is None:
                sim.G,_=startup.runtime_graph(startup.load_graph(Path(sim.GRAPH_PATH).read_bytes()));sim.clear_path_cache();sim.INPUT_FINGERPRINTS['road_graph']={'filename':graph_name,'sha256':hashlib.sha256(graph_raw).hexdigest(),'size_bytes':len(graph_raw)}
            need(sim.G.is_directed() and (len(sim.G),sim.G.number_of_edges())==(331,717),'Native UM routing');return sim.G
        def directed_reference(coords):
            need({tuple(x) for x in coords}=={tuple(r['parking']) for r in catalog},'Registry mismatch');return startup.directional_catalog(sim.G,catalog,sim._hotspot_node_weights(),sim._od_marginals,sim.estimate_direct_pickup_completion_s,sim.DEPOT_MAX_PICKUP_TIME_S)
        sim.load_graph=directed_load;sim.find_common_benchmark_depot=directed_reference
    sim.initialise_benchmark()
    if net=='UM':sim.INPUT_FINGERPRINTS['depot_registry']={'filename':'UM_depot_registry.json','sha256':hashlib.sha256(reg_raw).hexdigest(),'size_bytes':len(reg_raw)}
    else:need(not sim.G.is_directed() and len(sim.G)==474 and sim.ROUTING_MODE=='directed' and sim.ROUTING_G.is_directed(),'UTP graph separation')
    need(sim.INPUT_FINGERPRINTS['road_graph']['sha256']==hashlib.sha256(graph_raw).hexdigest() and sim.INPUT_FINGERPRINTS['hotspots']['sha256']==hashlib.sha256(hot).hexdigest(),'Graph/hotspot provenance');need(sim._SHARED_RIDE_ENGINE is None,'Unexpected engine')
    param=root/'evidence'/('E0_parameter_DRAFT.json' if model=='E0' else 'ESOGU_parameter_DRAFT.json');
    if override:configure_energy(sim,param,sha(param),model)
    else:need(model=='E0','Absent override only for E0')
    return sim,raw,work,candidate

def child(root,case,net,sc,model):
    sim,raw,work,candidate=initialise(root,case,net,sc,model)
    guard_count=check_guards((work/'app.py').read_bytes())
    # Pure canonical preparation and isolated reset-prefix capture only. The actual
    # execution functions are NEVER restored or called.
    tq=read(root/'outputs/TQ_DRAFT.json');jobs=[j for j in tq if j['category']=='TQ_COVERAGE' and j['network']==net and j['scenario']==sc and j['model']==model];replays=[]
    if model=='E0':
        refs=read(root/'evidence/UTP_replay_references.json' if net=='UTP' else root/'outputs/UM_REPLAY_REFERENCES.json')
        for ref in refs:
            j=ref['job']
            if j['scenario']!=sc:continue
            replays.append((ref,{**j,'job_id':j['id'],'soc_milli':round(j['soc']*1000),'total_ports':sum(j['ports'])}))
    records=[]
    for j in jobs+[j for ref,j in replays]:
        b,h=ensure_canonical(sim,j);p=prepare_payload(sim,raw,j,b);p['kind']='technical_preparation' if j in jobs else 'historical_preparation'
        if j not in jobs:
            ref=next(ref for ref,k in replays if k==j);need(h==ref['canonical_sha256'],'Historical workload mismatch '+j['job_id']); old=read(root/'historical_settings'/net/(j['job_id']+'.json'));need(p['fleet_sha256']==hashlib.sha256(json.dumps(old['initial_fleet'],sort_keys=True).encode()).hexdigest(),'Historical initial fleet mismatch '+j['job_id']);p['historical_initial_fleet_match']=True
        records.append(p)
    need(sim._SHARED_RIDE_ENGINE is None and not (work/'results').exists() and not any(sim.RUN.get(k,False) for k in ('headless_running','batch_running','experiment_started')),'Unexpected live run or outputs');check_guards((work/'app.py').read_bytes());check_manifest(candidate)
    report={'network':net,'scenario':sc,'model':model,'guard_count':guard_count,'records':records,'simulations_executed':0,'engine_steps_executed':0,'execution_authorised':False};(case/'PREPARATION.json').write_text(json.dumps(report,indent=2)+'\n');print(net,sc,model,'PASS',len(records),flush=True)

def parent():
    dl,ps=paths();update=checked(dl/'W9_STEP02_offline_update.zip',UPDATE_SHA);home=Path(tempfile.mkdtemp(prefix='W9_GUARDED_PREPARATION_',dir=dl));root=home/'update';root.mkdir();z=zipfile.ZipFile(update);need(z.testzip() is None,'Update ZIP');
    for n in z.namelist():need((root/n).resolve().is_relative_to(root),'Unsafe ZIP member')
    z.extractall(root);check_manifest(root);need(sys.dont_write_bytecode and sys.flags.optimize==0,'Use -B without -O')
    # Copy the supplied audit/semantic validator from this update script's sibling when available.
    # In the stdin invocation the bootstrap writes both scripts into a fresh directory.
    shutil.copyfile(Path(__file__).with_name('w9_binding_audit.py'),root/'code/w9_binding_audit.py')
    # Reuse the verified metadata exports; do not copy historical archives.
    evidence=checked(dl/'W9_REMAINING_BINDINGS_rsi_zkw_.zip','a92423f15a43b77347eabe592476ac6befdeb51b9bd66e59ae95b0581ae37db6')
    with zipfile.ZipFile(evidence) as ez:
        for net in ('UTP','UM'):
            dest=root/'historical_settings'/net;dest.mkdir(parents=True)
            refs=read(root/'evidence/UTP_replay_references.json' if net=='UTP' else root/'outputs/UM_REPLAY_REFERENCES.json')
            for ref in refs:
                jid=ref['execution_id'];(dest/(jid+'.json')).write_bytes(ez.read(f'replay/{net}/{jid}/run_settings.json'))
    reports=[]
    for net in ('UTP','UM'):
      for sc,model in [('nominal','E0'),('academic','E0'),('hostel','E0'),('academic','ESOGU')]:
        case=home/(net+'_'+sc+'_'+model);subprocess.run([sys.executable,'-I','-B','-u',str(Path(__file__).resolve()),'--child',str(root),str(case),net,sc,model],check=True);reports.append(read(case/'PREPARATION.json'))
    flat=[x for r in reports for x in r['records']];counts=Counter(x['kind'] for x in flat);need(counts=={'technical_preparation':80,'historical_preparation':24},'Preparation coverage');need(len({x['job_id'] for x in flat})==104,'Duplicate preparation identity')
    out=home/'W9_GUARDED_PREPARATION_REPORT.json';out.write_text(json.dumps({'status':'GUARDED_PREPARATION_PASS_EXECUTION_BLOCKED','counts':dict(counts),'runtime_groups':len(reports),'reports':reports,'simulations_executed':0,'engine_steps_executed':0,'execution_authorised':False},indent=2)+'\n');print('STATUS: GUARDED_PREPARATION_PASS_EXECUTION_BLOCKED');print('REPORT:',out);print('SHA256:',sha(out));print('Simulations executed: 0')
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        _,_,root,case,n,s,m=sys.argv;child(Path(root),Path(case),n,s,m)
    elif len(sys.argv)==1:parent()
    else:raise SystemExit('Only guarded preparation is supported. Execution blocked.')
