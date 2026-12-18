"""Read-only reconciliation of authenticated W9 inputs. No engine import."""
import argparse, ast, csv, hashlib, io, json, math, zipfile
from pathlib import Path, PurePosixPath
from collections import Counter
from numpy.random import SeedSequence

def need(x,msg):
    if not x: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def obj(b): return json.loads(b)
def verify_zip(p, expected=None):
    if expected: need(sha(p.read_bytes())==expected,'ZIP fingerprint '+p.name)
    z=zipfile.ZipFile(p); ns=z.namelist(); need(len(ns)==len(set(ns)) and z.testzip() is None,'ZIP integrity')
    for n in ns: need(not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts,'Unsafe member')
    return z

def manifest(z,name='SHA256SUMS.txt'):
    rows=[x.split(None,1) for x in z.read(name).decode().splitlines() if x.strip()]; m={n.removeprefix('./'):h for h,n in rows};need(len(m)==len(rows),'Duplicate manifest entry');need(all(sha(z.read(n))==h for n,h in m.items()),'Manifest mismatch');return m

def csvrows(raw,header=None):
    a=list(csv.reader(io.StringIO(raw.decode('utf-8-sig'))));need(a and len(set(a[0]))==len(a[0]),'CSV header');need(header is None or a[0]==header,'CSV schema');need(all(len(x)==len(a[0]) for x in a[1:]),'CSV row width');return [dict(zip(a[0],x)) for x in a[1:]]
def integer(v):
    need(type(v) is str and v.isascii() and v.isdecimal(),'Noninteger field');return int(v)
def canonical(raw,graph=None):
    a=csvrows(raw,['request_id','pickup_node','dropoff_node','arrival_time_s','max_wait_s']);need(len(a)==150,'Canonical count'); pairs=[]; times=[]
    for i,r in enumerate(a,1):
        need(integer(r['request_id'])==i and integer(r['max_wait_s'])==480,'Canonical ID/wait');u,v=integer(r['pickup_node']),integer(r['dropoff_node']);t=float(r['arrival_time_s']);need(u!=v and math.isfinite(t) and 0<=t<=1800,'Canonical OD/time');pairs.append((u,v));times.append(t)
        if graph is not None: need(u in graph and v in graph,'Unknown node')
    need(len(set(pairs))==150 and times==sorted(times),'Duplicate OD or arrival order');return sha(raw)

def derive(s,k):return sum(int(w)<<(32*i) for i,w in enumerate(SeedSequence([2,s,k]).generate_state(4)))
def draft_seed(stage,n,i):return int.from_bytes(hashlib.sha256(f'W9|{stage}|{n}|{i}'.encode()).digest()[:8],'big')>>1

def flat(x):
    if type(x) is int:yield x
    elif isinstance(x,list):
        for v in x:yield from flat(v)
    elif isinstance(x,dict):
        for v in x.values():yield from flat(v)
    else:raise ValueError('Unexpected seed pool leaf')

def main(root):
    r=verify_zip(root/'W9_REMAINING_BINDINGS_rsi_zkw_.zip','a92423f15a43b77347eabe592476ac6befdeb51b9bd66e59ae95b0581ae37db6');m=manifest(r);need(set(m)==set(r.namelist())-{'SHA256SUMS.txt'},'Incomplete manifest');report=obj(r.read('REPORT.json'));need(report['status']=='REMAINING_BINDINGS_COLLECTED_NOT_APPROVAL' and not report['missing'] and report['simulations_executed']==report['frozen_inputs_modified']==0 and report['execution_authorised'] is False,'Collection scope');inv={x['file']:x for x in report['inventory']};need(len(inv)==147 and set(inv)==set(m)-{'REPORT.json'} and all(m[n]==x['sha256'] for n,x in inv.items()),'Inventory disagreement')
    l=verify_zip(root/'W9_LOCAL_EVIDENCE_8xvvy_7u.zip','998471dc34405340db5c6650af3dd54cc65a5722ae53b6299e30795d6827f2cd');manifest(l);idx=obj(l.read('LOCAL_EVIDENCE_INDEX.json'))['inventory'];need(all(sha(l.read(x['copy']))==x['sha256'] for x in idx),'Prior evidence index')
    def old(name,h=None):
        found={x['copy'] for x in idx if Path(x['original']).name==name and (h is None or h==x['sha256'])};need(len(found)==1,'Missing/ambiguous '+name);return l.read(next(iter(found)))
    exact=obj(old('T1D_01B3_EXACT_POOL_REPORT.json','92706c75a2498e15bfe4f57a539c77a09a6e0fa779ef4b98555217c651f7c681'));need(m['seeds/exact_historical_pools.json']==exact['reconstructed_pools_sha256'] and m['seeds/previous_collision_check.json']==exact['collision_report_sha256'],'Pool anchor mismatch');p=obj(r.read('seeds/exact_historical_pools.json'));previous=obj(r.read('seeds/previous_collision_check.json'));need(previous['pass'] and exact['pool_nesting_pass'],'Prior audit failure')
    pools={k:set(p[k]['seed_values']) for k in ('W1','W2','W3')};need([len(pools[k]) for k in pools]==[659,724,852] and pools['W1']<=pools['W2']<=pools['W3'],'Exact pool counts/nesting');need(len(set(p['historical_seed_values']))==1168 and len(set(p['qualification_seed_values']))==188 and len(set(p['W5A_seed_values']))==8,'Numeric inventory counts')
    hist=obj(old('historical_seed_registry.json'));w4=obj(old('W4_PROTOCOL_DRAFT.json'));w5=obj(old('W5_MAIN_RELEASE.json'));design=obj(old('W5_COMBINED_DESIGN_DRAFT.json',w5['design_sha256']));qual=obj(old('T1D_01B3_QUALIFICATION_RECONCILIATION.json'));t1d={int(x['seed']) for x in csvrows(old('T1D_seeds_DRAFT.csv'))};defaults=obj(verify_zip(root/'W9_STEP02_offline_update.zip','de39a03c413172f92c49b6e15e3d0048cdf8d274e1899411d3002595a323700a').read('evidence/engine_default_trial_seeds.json'))['engine_default_TRIAL_SEEDS']
    trials={s for x in hist.values() for k in ('trial_seeds','replay_seeds') for s in flat(x[k])}|set(flat(w4['seed_pools']))|set(flat(design['seed_pools']))|set(p['W5A_seed_values'])|{x['trial_seed'] for x in qual['run_summaries']}|{x['job']['seed'] for x in w5['qualification_bindings']}|t1d|set(defaults)
    # Keep numeric exclusions separate from confirmed trial identities. For conservatism derive version-2 streams from all recovered values too, without claiming they were actually used as trial seeds.
    nums=set(p['historical_seed_values'])|set.union(*pools.values())|set(p['qualification_seed_values'])|set(p['W5A_seed_values'])|set(qual['qualification_seed_values']);all_values=trials|nums; streams={derive(s,k) for s in trials for k in range(1,5)}; conservative={derive(s,k) for s in all_values for k in range(1,5)}
    new=[draft_seed(stage,n,i) for stage,size in [('TQ',40),('CAL',8),('CONF-A',16),('CONF-C',32)] for n in ('UTP','UM') for i in range(size)];ns=[derive(s,k) for s in new for k in range(1,5)];need(len(set(new))==192 and len(set(ns))==768 and not set(new)&set(ns),'Internal RNG collision');need(not (set(new)|set(ns))&(all_values|conservative),'Historical RNG collision')
    upd=verify_zip(root/'W9_STEP02_offline_update.zip','de39a03c413172f92c49b6e15e3d0048cdf8d274e1899411d3002595a323700a');manifest(upd);checks={}
    for name in ['backend_source_w9_candidate.py','backend_source_w9_um_candidate.py']:
        tree=ast.parse(upd.read('code/'+name));fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='derive_trial_seed');ctx={'SEED_DERIVATION_VERSION':2,'SEED_STREAM_IDS':dict(demand=1,arrival=2,algorithm=3,initial_soc=4)};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<isolated RNG function>','exec'),ctx);checks[name]=sum(derive(s,k)==ctx['derive_trial_seed'](s,lab) for s in new for k,lab in enumerate(('demand','arrival','algorithm','initial_soc'),1));need(checks[name]==768,'RNG mismatch')
    # Anchor historical startup source subset against original manifest, not merely collector checksums.
    cmanifest={n.removeprefix('./'):h for h,n in (x.split(None,1) for x in old('SHA256SUMS.txt','a966a74b2938251cca4738770808bebc83ed82f70e1e8e965040812a0080576a').decode().splitlines())}; direct=0; unlisted=[]
    for n in m:
        if not n.startswith('candidate/'):continue
        rel=n[len('candidate/'):]
        if rel in cmanifest:need(m[n]==cmanifest[rel],'Original candidate source drift '+rel);direct+=1
        else:unlisted.append(rel)
    base=obj(r.read('candidate/technical/R18_9_isolated_integration_v1/baseline/BASELINE.json'));need(m['um_source/UM_road_graph.graphml']==base['original_source']['graph']['sha256'] and m['um_source/UM_depot_registry.json']==base['original_source']['registry']['sha256'],'UM source binding');need(m['validation/frozen_historical_validator.txt']=='14f58c95f8b8d528ef1db08c623b63957c42fb27d0fbc7caabb50265209d23fe','Historical validator hash')
    # Cross-check every supplied replay record against its independently anchored original receipt.
    w8=verify_zip(root/'W8_RINENG_FINAL_REVIEW_n01sb2lv.zip','34c0ae43615e90336ed60226e672fae90e8eea5f41a3efa77869e9e71b8c93d0');t1rel=obj(old('T1D_RELEASE_CANDIDATE.json'));w5camp=obj(old('campaign_summary.json','4143caa59d80bf53135dab8de6adc3efc6b283a1dae423a72d937a3a17853e88'));w8accept=[n for n in w8.namelist() if n.endswith('/STEP_04_FINAL_ACCEPTANCE.json')];need(len(w8accept)==1,'Missing T1D acceptance');acc=obj(w8.read(w8accept[0]));need(acc['release_sha256']==sha(old('T1D_RELEASE_CANDIDATE.json')) and w5camp['release_sha256']==sha(old('W5_MAIN_RELEASE.json')),'Historical release anchor'); refs=obj(upd.read('evidence/UTP_replay_references.json'))+obj(upd.read('outputs/UM_REPLAY_REFERENCES.json'));rep={(x['network'],x['execution_id']):x for x in report['replay_archives_verified']};need(len(refs)==len(rep)==24,'Replay count');verified=[]
    for ref in refs:
        j=ref['job'];jid=ref['execution_id'];net=j['network'];key=(net,jid);a=rep[key];need(a['archive_sha256']==ref['archive_sha256'] and a['verified_members']==37,'Replay report drift')
        if net=='UTP': raw=w8.read(next(n for n in w8.namelist() if n.endswith('/analysis_receipts/'+jid+'.json')));anchor=acc['receipt_sha256'][jid]
        else:
            entry=next(x for x in idx if x['original'].endswith('/'+jid+'/controller_receipt.json'));raw=l.read(entry['copy']);anchor=w5camp['receipt_sha256'][jid]
        need(sha(raw)==anchor==ref['receipt_sha256'],'Receipt anchor drift');rec=obj(raw);need(rec['job']==j and rec['archive_sha256']==a['archive_sha256'] and rec['archive_validated'] and len(rec['file_manifest'])==37,'Receipt identity')
        b={name:r.read(f'replay/{net}/{jid}/{name}') for name in ('canonical_requests.csv','run_settings.json','run_summary.csv')}
        for name,data in b.items():
            paths=[n for n in rec['file_manifest'] if n.endswith('/results/'+jid+'/'+name)];need(len(paths)==1 and sha(data)==rec['file_manifest'][paths[0]],'Replay member mismatch '+jid+' '+name)
        wh=canonical(b['canonical_requests.csv']);need(wh==ref['canonical_sha256']==rec['core']['canonical_sha256'],'Canonical hash disagreement');settings=obj(b['run_settings.json']);s=csvrows(b['run_summary.csv']);need(len(s)==1,'Summary row count');s=s[0];need(s['run_id']==jid and s['scenario']=='S4' and integer(s['trial_index'])==0 and integer(s['trial_seed'])==j['seed'] and s['algorithm']==j['algorithm'] and integer(s['fleet_size'])==12 and integer(s['spawned_requests'])==150,'Summary identity');registered=settings['network_validation']['job']; expected_job={k:v for k,v in j.items() if k!='routing'} if net=='UTP' else j; need(net!='UTP' or settings['network_validation']['routing']==j['routing']=='directed','Routing context mismatch');need(registered==expected_job and settings['configured_seeds']['TRIAL_SEED']==j['seed'] and settings['canonical_workload']['sha256']==wh and settings['research_configuration']['charging_ports_by_station']==dict(zip(j['roles'],j['ports'])),'Settings identity');need(integer(s['completed_requests'])==rec['core']['completed_requests'] and integer(s['uncompleted_requests'])==rec['core']['unserved_requests'] and integer(s['completed_requests'])+integer(s['uncompleted_requests'])==150,'Endpoint disagreement')
        for k,lab in enumerate(('demand','arrival','algorithm','initial_soc'),1):need(integer(s[lab+'_seed'])==derive(j['seed'],k)==settings['configured_seeds'][lab.upper()+'_SEED'],'Replay RNG disagreement')
        verified.append({'network':net,'job_id':jid,'canonical_sha256':wh,'receipt_sha256':anchor,'archive_sha256':a['archive_sha256'],'exported_member_hashes':{k:sha(v) for k,v in b.items()},'completed':integer(s['completed_requests']),'unserved':integer(s['uncompleted_requests'])})
    return {'status':'BINDING_EVIDENCE_VERIFIED_EXECUTION_BLOCKED','manifest_entries':len(m),'inventory_files':len(inv),'exact_pool_counts':{k:len(v) for k,v in pools.items()},'known_trial_values':len(trials),'numeric_exclusions':len(nums),'combined_numeric_values':len(all_values),'derived_streams_from_known_trials':len(streams),'conservative_derived_streams':len(conservative),'new_trial_values':len(new),'new_stream_values':len(ns),'collisions':0,'candidate_rng_checks':checks,'historical_limitations':{'previous_scan_distinct_values_reported':previous['collected_distinct_values'],'previous_scan_all_values_available':False,'previous_stream_derivations_reported':exact['reference_stream_derivations'],'prior_inspection_issues':len(exact['preserved_historical_inspection_issues']),'pre_W1_original_sources_verified_here':False},'original_candidate_manifest_members_verified':direct,'candidate_members_not_directly_listed_in_original_manifest':unlisted,'UM_graph_registry_verified':True,'historical_validator_verified':True,'replay_archives_locally_reported_verified':len(verified),'local_archive_members_reported_verified':sum(x['verified_members'] for x in rep.values()),'exported_replay_members_independently_verified':len(verified)*3,'canonical_rows_independently_verified':len(verified)*150,'replay_cases':verified,'simulations_executed':0,'execution_authorised':False}

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('input_root',type=Path);a.add_argument('--output',type=Path);x=a.parse_args();res=main(x.input_root);raw=json.dumps(res,indent=2,allow_nan=False)+'\n';print(raw,end=""); 
    if x.output:
        with x.output.open('x') as f:f.write(raw)
