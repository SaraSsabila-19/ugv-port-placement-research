"""Read-only evidence validation, seed exclusion and UM receipt binding. No engine import."""
import ast,csv,hashlib,io,json,sys,zipfile
from pathlib import Path
from w9_design import *
from w9_seed_audit import derive,audit,STREAMS

def digest(b):return hashlib.sha256(b).hexdigest()
def flat(x):
    if type(x) is int:yield x
    elif isinstance(x,dict):
        for v in x.values():yield from flat(v)
    elif isinstance(x,list):
        for v in x:yield from flat(v)
    else:raise ValueError('Unexpected seed pool leaf')
def main(path,root):
    need(sha(path)=='998471dc34405340db5c6650af3dd54cc65a5722ae53b6299e30795d6827f2cd','Local evidence ZIP fingerprint')
    with zipfile.ZipFile(path) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'ZIP integrity')
        manifest=dict((n,h) for h,n in (line.split('  ',1) for line in z.read('SHA256SUMS.txt').decode().splitlines()))
        need(set(manifest)=={n for n in z.namelist() if Path(n).name!='SHA256SUMS.txt'} and all(digest(z.read(n))==h for n,h in manifest.items()),'Manifest mismatch')
        index=json.loads(z.read('LOCAL_EVIDENCE_INDEX.json'));inv=index['inventory'];need(not index['missing'] and index['simulations_executed']==index['frozen_inputs_modified']==0,'Collection scope')
        need(all(digest(z.read(r['copy']))==r['sha256'] for r in inv),'Index mismatch')
        def file(name,expected=None):
            refs={r['copy'] for r in inv if Path(r['original']).name==name and (expected is None or r['sha256']==expected)}
            need(len(refs)==1,'Ambiguous or missing '+name);return z.read(next(iter(refs)))
        def obj(n,h=None):return json.loads(file(n,h))
        rel=obj('T1D_RELEASE_CANDIDATE.json','20aa73409df4577b5b3e85d710b2d9b62035ae17ef8ae5e1bdde07b242c7eef7')
        w5=obj('W5_MAIN_RELEASE.json','542438ca67a601935f9f7072b1a88e448e0fc218840168a73417eac3ab7324be')
        camp=obj('campaign_summary.json','4143caa59d80bf53135dab8de6adc3efc6b283a1dae423a72d937a3a17853e88')
        need(camp['release_sha256']==digest(file('W5_MAIN_RELEASE.json')) and camp['jobs_completed']==7248 and len(camp['receipt_sha256'])==7248,'W5 completion identity')
        hist=obj('historical_seed_registry.json');w4=obj('W4_PROTOCOL_DRAFT.json');need(digest(file('historical_seed_registry.json'))==w4['historical_seed_registry_sha256'],'W4 historical registry hash')
        pools={k:set(flat(v)) for k,v in w4['seed_pools'].items()};need({k:len(v) for k,v in pools.items()}=={'pilot':4,'technical':2,'confirmatory':128},'W4 pool counts')
        for k,n in [('pilot','PILOT_RELEASE.json'),('confirmatory','CONFIRM_RELEASE.json')]:need({j['seed'] for j in obj(n)['jobs']}==pools[k],'W4 release mismatch')
        history={s for v in hist.values() for k in ('trial_seeds','replay_seeds') for s in flat(v[k])};need(len(history)==640,'Historical registry count')
        design=obj('W5_COMBINED_DESIGN_DRAFT.json',w5['design_sha256']);w5seeds=set(flat(design['seed_pools']));need(len(w5seeds)==154 and w5seeds=={j['seed'] for j in design['jobs']},'W5 seed pool mismatch')
        pilot=obj('W5A_EXECUTION_CONTRACT_DRAFT.json');ps={x['job']['seed'] for x in pilot['job_bindings']};need(len(ps)==8,'Pilot seed count')
        w4manifest=file('SHA256SUMS.txt',pilot['candidate_manifest_sha256']);wm={n.removeprefix('./'):h for h,n in (line.split(None,1) for line in w4manifest.decode().splitlines())}
        for n in ('W4_PROTOCOL_DRAFT.json','PILOT_RELEASE.json','CONFIRM_RELEASE.json','historical_seed_registry.json'):need(digest(file(n))==wm[n],'W4 anchored member drift')
        cover=obj('T1D_01B3_FINAL_COVERAGE_REVIEW.json','cfab808fc5daaa3935b1f18bb618f7c60ff4f59bfce0f60084fe6bd2444c17d5');qual=obj('T1D_01B3_QUALIFICATION_RECONCILIATION.json','e607a810baef2fb28c222fc4bb47aac364d9618cfd09e8958644e6b363225801');exact=obj('T1D_01B3_EXACT_POOL_REPORT.json','92706c75a2498e15bfe4f57a539c77a09a6e0fa779ef4b98555217c651f7c681')
        need(ps==set(cover['w5a_contract_seeds']) and cover['w5a_contracts_agree'] and cover['w5a_release_contains_all_eight'],'W5A reconciliation')
        qvalues=set(qual['qualification_seed_values']);need(len(qvalues)==188 and qvalues=={v for r in cover['qualification_records'] for v in r['seed_values']},'Qualification reconciliation')
        qtrials={r['trial_seed'] for r in qual['run_summaries']}|{x['job']['seed'] for x in w5['qualification_bindings']}
        t1d={int(r['seed']) for r in csv.DictReader(io.StringIO(file('T1D_seeds_DRAFT.csv').decode()))};need(len(t1d)==33,'T1D seeds')
        default=set(json.loads((root/'evidence/engine_default_trial_seeds.json').read_text())['engine_default_TRIAL_SEEDS'])
        trials=history|set.union(*pools.values())|w5seeds|ps|qtrials|t1d|default
        result=audit(trials,qvalues);need(result['pass_available_only'],'Collision against recovered evidence')
        # Compare actual pure RNG function in both guarded sources; never import engine.
        new=[seed(stage,n,i) for stage,size in [('TQ',40),('CAL',8),('CONF-A',16),('CONF-C',32)] for n in NETS for i in range(size)]
        counts={}
        for name in ['backend_source_w9_candidate.py','backend_source_w9_um_candidate.py']:
            tree=ast.parse((root/'code'/name).read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='derive_trial_seed');ns={'SEED_DERIVATION_VERSION':2,'SEED_STREAM_IDS':STREAMS};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<isolated RNG>','exec'),ns);counts[name]=sum(derive(s,k)==ns['derive_trial_seed'](s,k) for s in new for k in STREAMS);need(counts[name]==768,'Runtime RNG derivation mismatch')
        refs=[];want={(sc,f,p) for sc in SCENARIOS for f in FLEETS for p in ('Pplus','Pminus')}
        for jid in index['UM_replay_selected_ids']:
            matches=[r for r in inv if r['original'].endswith('/'+jid+'/controller_receipt.json')];need(len(matches)==1,'Receipt identity');r=matches[0];rec=json.loads(z.read(r['copy']));j=rec['job'];need(r['sha256']==camp['receipt_sha256'][jid] and rec['archive_validated'] and j['id']==jid and j['network']=='UM' and j['algorithm']=='greedy' and j['roles']==ROLES['UM'] and j['stage']=='W5B' and rec['identity']['release_sha256']==camp['release_sha256'],'UM reference metadata');key=(j['scenario'],j['fleet_id'],j['port_id']);need(key in want,'Replay cell mismatch');want.remove(key);refs.append(dict(execution_id=jid,job=j,receipt_sha256=r['sha256'],archive_sha256=rec['archive_sha256'],canonical_sha256=rec['core']['canonical_sha256'],archive_path=str(Path(r['original']).parent/'archive.zip'),receipt_path=r['original']))
        need(not want and len(refs)==12 and len({r['job']['seed'] for r in refs})==12,'UM replay coverage')
        tq=technical(json.loads((root/'evidence/UTP_replay_references.json').read_text()))
        for j in tq:
            if j['category']=='TQ_REPLAY' and j['network']=='UM':j['reference']=refs[j['slot']]
        need(len(tq)==128 and all(j.get('reference') is not None for j in tq if j['category']=='TQ_REPLAY'),'Replay slots incomplete')
        for name,data in [('TQ_DRAFT.json',tq),('CAL_DRAFT.json',calibration()),('CONF_C_DRAFT.json',charger()),('UM_REPLAY_REFERENCES.json',refs)]: (root/'outputs'/name).write_text(json.dumps(data,indent=2)+'\n')
        result.update(status='RECOVERED_EVIDENCE_PASS_SCOPE_LIMITED',manifest_entries=len(manifest),inventory_records=len(inv),unique_evidence_files=len({r['copy'] for r in inv}),W4_seed_counts={k:len(v) for k,v in pools.items()},W5A_seed_count=len(ps),W5_confirmatory_seed_count=len(w5seeds),qualification_numeric_values=len(qvalues),qualification_trial_seeds=len(qtrials),engine_rng_checks=counts,UM_references_bound=len(refs),UM_replay_slots_bound=24,exact_pool_report_authenticated=True,exact_pool_values_supplied=False,qualification_values_scope='188 numeric exclusions, not all are trial seeds',W4_manifest_anchor_verified=True,nested_manifest_verified_via_index=True,historical_seed_audit_complete=False,missing_exact_pool_file=exact['reconstructed_pools'],missing_exact_pool_sha256=exact['reconstructed_pools_sha256'],simulations_executed=0,execution_authorised=False)
        (root/'outputs/RECOVERED_EVIDENCE_AUDIT.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main(Path(sys.argv[1]),Path(__file__).resolve().parents[1])
