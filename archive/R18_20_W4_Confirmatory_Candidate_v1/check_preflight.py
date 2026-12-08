"""No-engine W4 worker preflight; only technical namespace workloads."""
import argparse,ast,csv,io,logging,math,random,sys,subprocess,platform,shutil
from pathlib import Path
from typing import NamedTuple,Tuple
from types import SimpleNamespace
from production_contract import *
import production_worker as worker

def offline_workloads(source,w2):
    import networkx as nx,pandas as pd,numpy as np
    p,b,raw,guarded,guards=worker.startup.static(source,w2)
    tree=ast.parse(raw);names={'derive_trial_seed','prepare_canonical_trial','generate_trial_arrival_schedule','CanonicalRequest'}
    definitions=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names];need({n.name for n in definitions}==names,'Original workload definitions missing')
    constants={'SEED_STREAM_IDS','SEED_DERIVATION_VERSION'};found={n.targets[0].id:ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in constants};need(set(found)==constants,'Seed stream definitions missing')
    g,_=worker.startup.runtime_graph(worker.startup.load_graph(worker.startup.verified_bytes(source,b['original_source']['graph'])))
    out=[];seen=set()
    for s in SCENARIOS:
        hot=worker.startup.verified_bytes(BASE,b['candidate_inputs'][s]);records=[dict(r,node=int(r['node']),demand_weight=float(r['demand_weight']) if r['demand_weight'].strip() else None) for r in csv.DictReader(io.StringIO(hot.decode('utf-8-sig')))];need(len(records)==243,'Hotspots')
        ns={**found,'NamedTuple':NamedTuple,'Tuple':Tuple,'G':g,'HOTSPOT_DATA':records,'nx':nx,'pd':pd,'math':math,'random':random,'logger':logging.getLogger('offline'),'ARRIVAL_WINDOW_S':1800,'MAX_WAIT_S':480}
        exec(worker.startup.boundary.selected_functions(raw),ns);exec(compile(ast.Module(body=definitions,type_ignores=[]),'<frozen workload functions>','exec'),ns)
        sim=SimpleNamespace(**ns)
        for i in range(SIZES['technical']):
            j=next(j for j in jobs('technical') if j['scenario']==s and j['seed_index']==i);data,h=worker.workload(sim,j);data2,h2=worker.workload(sim,j);need(data==data2 and h==h2 and h not in seen,'Workload repeat/distinctness');seen.add(h)
            out.append({'scenario':s,'seed_index':i,'canonical_sha256':h,'requests':150})
    return {'status':'OFFLINE_WORKLOAD_FUNCTIONS_PASS','source_fingerprints':len(p['fingerprints']),'guarded_entry_points':len(guards),'original_execution_definitions':len(worker.original_functions(raw))+len(worker.extract_methods(raw)),'workloads':out,'experimental_simulations_executed':0,'environment':{'python':platform.python_version(),'numpy':np.__version__,'networkx':nx.__version__,'pandas':pd.__version__}}

def live(source,w2,root,out):
    p=check_draft();need(sys.flags.optimize==0 and sys.dont_write_bytecode,'Use -B without optimisation')
    need(not root.exists() and root.parent.is_dir() and not out.exists() and out.parent.is_dir() and all(not q.is_relative_to(k) for q in (root,out) for k in (source,w2,HERE)) and not out.is_relative_to(root),'Unsafe workspace/output')
    need(shutil.disk_usage(root.parent).free>=8*1024**3,'Preflight storage gate')
    reference=read(HERE/'offline_workload_report.json');expected={(r['scenario'],r['seed_index']):r['canonical_sha256'] for r in reference['workloads']};need(len(expected)==6,'Offline workload reference incomplete')
    root.mkdir();write(root/'protocol_draft.json',p);results=[];matched={}
    for s in SCENARIOS:
        case=root/s;case.mkdir();report=case/'worker_report.json'
        with (case/'worker.log').open('xb') as log:
            rc=subprocess.run([sys.executable,'-B',str(HERE/'production_worker.py'),'--source-root',str(source),'--w2-root',str(w2),'--case',str(case),'--scenario',s,'--output',str(report)],cwd=case,stdout=log,stderr=subprocess.STDOUT,timeout=300)
        need(rc.returncode==0,'Worker preflight failed; inspect '+str(case/'worker.log'))
        r=read(report);need(r['scenario']==s and r['compiled_execution_definitions']==7 and r['simulation_executed'] is False,'Worker scope mismatch')
        need([x['job'] for x in r['jobs']]==[j for j in jobs('technical') if j['scenario']==s],'Worker job coverage')
        for x in r['jobs']:
            j=x['job'];check_job(j);key=(s,j['seed_index']);h=x['canonical_sha256'];need(x['requests']==150 and x['repeat_exact'] is True and x['placement_verified'] is True and expected[key]==h and matched.setdefault(key,h)==h,'Workload mismatch')
        need(not list(case.rglob('headless_status.json')),'Unexpected simulation output')
        results.append(r);print('PASS guarded workload preflight:',s,flush=True)
    need(len(matched)==6 and len(set(matched.values()))==6,'Workload coverage')
    result={'status':'W4_WORKLOAD_PREFLIGHT_PASS_EXECUTION_BLOCKED','draft_protocol_sha256':sha(HERE/'W4_PROTOCOL_DRAFT.json'),'historical_replay_audit':p['historical_replay_audit'],'historical_seed_count':p['historical_seeds_checked'],'technical_job_descriptors_checked':48,'distinct_workloads':6,'unique_technical_request_rows':900,'pilot_jobs_proposed':96,'confirmatory_jobs_proposed':3072,'worker_reports':results,'experimental_simulations_executed':0,'historical_replays_executed':0,'production_campaign_runner_validated':False,'w4_execution_authorised':False,'workspace':str(root)}
    write(out,result);print(result['status']);print('Technical job descriptors: 48 | Unique workloads: 6 | Experimental simulations: 0');print('Output:',out)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--source-root',type=Path,required=True);ap.add_argument('--w2-root',type=Path,required=True);ap.add_argument('--workspace',type=Path);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--offline-only',action='store_true');a=ap.parse_args();s=a.source_root.resolve(strict=True);w=a.w2_root.resolve(strict=True);o=a.output.resolve();need(not o.exists() and not any(o.is_relative_to(k) for k in (s,w)),'Unsafe output')
    if a.offline_only:write(o,offline_workloads(s,w))
    else:
        need(a.workspace is not None,'Workspace required');live(s,w,a.workspace.resolve(),o)
