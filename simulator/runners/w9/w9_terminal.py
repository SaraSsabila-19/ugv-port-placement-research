"""W9 terminal validation and normalized diagnostic sidecar; no engine import."""
import ast,csv,hashlib,json,math
from collections import Counter
from pathlib import Path
from w9_design import need
from w9_binding_audit import canonical

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def functions(path,names,namespace):
    t=ast.parse(Path(path).read_text());ns=dict(namespace)
    found=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name in names]
    need({n.name for n in found}==set(names),'Frozen function inventory')
    exec(compile(ast.Module(body=found,type_ignores=[]),str(path),'exec'),ns)
    return ns

def historical_namespace(root,work,engine_hash,soc,ports):
    need(__debug__,'Assertions required')
    source=root/'frozen_reference/frozen_validator.py.txt'
    need(sha(source)=='14f58c95f8b8d528ef1db08c623b63957c42fb27d0fbc7caabb50265209d23fe','Frozen validator drift')
    ns=functions(source,('sha','read_json','csv_rows','number'),{'Path':Path,'hashlib':hashlib,'json':json,'csv':csv,'math':math,'Counter':Counter})
    # Only validate_archive is adapted. Its diff is provided and all other checks retained.
    old=next(n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='validate_archive');text=ast.get_source_segment(source.read_text(),old)
    expected=text.replace('assert sum(portmap.values()) == 6','assert sum(portmap.values()) == sum(expected_ports.values())\n    assert 6 <= sum(portmap.values()) <= 12')+'\n'
    need((root/'code/w9_historical_validator_function.py').read_text()==expected,'Unreviewed historical validator change')
    m=work/'historical_source_expectation.json';m.write_text(json.dumps({'original_source_sha256':{'app.py':engine_hash}},sort_keys=True)+'\n')
    ns.update(ROOT=work,MANIFEST=m,EXPECTED_REQUESTS=150,EXPECTED_SOC=soc)
    exec(compile(expected,'<W9 port-generalized historical validation>','exec'),ns);return ns

def validate(root,attempt,folder,j,prepared,engine_hash):
    s=read(folder/'run_settings.json');st=read(folder/'headless_status.json');p=json.loads(json.dumps(prepared['settings'],allow_nan=False));homes=[r for r,c in zip(j['roles'],j['fleet']) for _ in range(c)];ports=dict(zip(j['roles'],j['ports']));soc=j['soc_milli']/1000
    for k in p:need(s.get(k)==p[k],'Live metadata differs from isolated capture: '+k)
    need(s['initial_fleet']==prepared['fleet'] and (folder/'canonical_requests.csv').read_bytes()==prepared['canonical'],'Reset payload drift')
    h=canonical(prepared['canonical']);need(h==j['canonical_sha256'],'Unbound workload')
    need(all(x.is_file() and not x.is_symlink() for x in folder.iterdir()),'Result directory shape')
    ref=root/'frozen_reference/w5a_controller_validator_draft.py.txt';need(sha(ref)=='5d74fbc892da099c262b6f15355722ea6ad2dd0bd0939f8df6916a6d9659af8c','Ledger prefix mismatch')
    # Exact source is also bound by the package manifest. Import only pure functions.
    ns=functions(ref,('rows','num','near','ledger'),{'math':math,'csv':csv,'Counter':Counter,'need':need,'read':read,'sha':sha,'GUARDED':engine_hash,'REQ':'01c6f428bf006f18b6d2658abb7c4cea94439540423d2360396f1508ac39be4d'})
    profile={'role_ids':j['roles'],'initial_vehicle_home_ids':homes,'charging_ports_by_station':ports,'operating_point':{'energy_model':p['parameters']},'input_mapping':[(k,k) for k in ('road_graph','hotspots')+ (('depot_registry',) if j['network']=='UM' else ())]}
    for k,_ in profile['input_mapping']:profile[k]=p['input_files'][k]
    core=ns['ledger'](folder,profile,150,j['seed'],0,j['algorithm'],j['job_id'],14400,soc)
    hns=historical_namespace(root,attempt,engine_hash,soc,ports)
    # ROOT must be the runtime parent containing scenario/results/id.
    hns['ROOT']=folder.parents[2]
    hist=hns['validate_archive'](folder,{'scenario_id':j['scenario'],'design_id':j['job_id'],'trial_index':0,'trial_seed':j['seed'],'algorithm':j['algorithm']},{'trial_seeds':[j['seed']],'designs':{j['job_id']:{'sites':j['roles'],'ports':ports,'fleet':j['fleet']}}})
    for k in ('canonical_sha256','completed_requests','unserved_requests'):need(core[k]==hist[k],'Independent terminal validator disagreement '+k)
    hist.pop('results_dir');return {'core':core,'historical':hist}

def diagnostics(folder,j,observer,core):
    st=read(folder/'headless_status.json')
    with (folder/'vehicle_results.csv').open(newline='') as stream:vs=list(csv.DictReader(stream))
    snapshot=observer.snapshot() if observer is not None else {};ids={str(v['vehicle_id']) for v in vs};need(len(vs)==len(ids)==12 and set(snapshot)<=ids,'Diagnostic vehicle coverage')
    rec={**j,'unserved':core['unserved_requests'],'energy_blocked_insertions':st['energy_blocked_insertions'],'energy_blocked_pairs':st['energy_blocked_pair_evaluations'],'vehicles':[]}
    with (folder/'request_wait_diagnostics.csv').open(newline='') as stream: wait=list(csv.DictReader(stream))
    need(len(wait)==150 and len({r['request_id'] for r in wait})==150,'Wait diagnostic coverage')
    for key in ('prediction_unavailable_insertions','baseline_unavailable_pairs'):
        need(all(r[key].isascii() and r[key].isdecimal() for r in wait),'Invalid wait diagnostic counter: '+key)
        rec[key]=sum(int(r[key]) for r in wait)
    for key in ('energy_blocked_insertions','energy_blocked_pairs'):need(type(rec[key]) is int and rec[key]>=0,'Invalid energy counter')
    for v in vs:
        ident=str(v['vehicle_id']);obs=snapshot.get(ident)
        if obs is None:obs={'calls':0,'incomplete_station_coverage':0,'no_route_candidates':0,'none_with_route':0,'energy_infeasible_candidates':0,'charging_dependent_candidates':0,'max_initial_need_Wh':0.0,'min_actual_slack_Wh':None,'min_no_charge_slack_Wh':None,'selected_requirement_mismatch':0,'service_only_rejections':0,'max_selected_initial_need_Wh':0.0}
        rec['vehicles'].append({'vehicle_id':ident,**obs,'withdrawn_Wh':float(v['energy_consumed_Wh']),'charged_Wh':float(v['energy_charged_Wh']),'minimum_SOC_Wh':float(v['minimum_SOC_Wh']),'shutdown_events':int(v['low_energy_shutdown_events'])})
    # No acceptance decision here: record all observations even if calibration would fail.
    return rec
