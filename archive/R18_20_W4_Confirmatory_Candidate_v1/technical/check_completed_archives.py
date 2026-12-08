"""R18.13b review-only completed archive lifecycle, not W4 production runner."""
import argparse, json, hashlib, sys, tempfile, zipfile, os
from pathlib import Path
from collections import Counter
import check_engine_fixtures as prior
from check_receipt_staging import audit
from receipt_staging import need,sha,digest
from completed_archive import run_case, original_functions
HERE=Path(__file__).resolve().parent
LIVE=HERE/'evidence/live_R18_13a.json'
PREV=HERE/'evidence/live_R18_12.json'

def audit_staging():
    p=json.loads(PREV.read_bytes());r=json.loads(LIVE.read_bytes());need(r['status']=='STAGING_RECEIPTS_PASS_EXPERIMENTS_BLOCKED' and r['prior_report_sha256']==digest(PREV),'Prior report mismatch');need(r['prior_audit']==audit(p),'Prior numerical audit mismatch')
    expected={(x['scenario'],x['cell'],a):x['profile_sha256'] for x in p['profiles'] for a in ('greedy','hungarian')};actual={};seen=set()
    for x in r['staging_receipts']:
        i=x['identity'];k=tuple(i[t] for t in ('scenario','cell','algorithm'));need(k not in actual and x['receipt_sha256'] not in seen,'Duplicate staging receipt');actual[k]=i['profile_sha256'];seen.add(x['receipt_sha256'])
        need(i['network_id']=='UM' and i['routing_mode']=='directed' and i['baseline_id']=='UM-W4-R18.8-CANDIDATE-V1' and i['approval_id']=='R18.9-APPROVAL-20261204','Receipt network identity mismatch')
        need(i['guarded_app_sha256']==p['guarded_app_sha256']==x['archive_checksums']['backend_source.py'] and i['wiring_script_sha256']==digest(HERE/'check_engine_fixtures.py') and i['receipt_staging_sha256']==digest(HERE/'receipt_staging.py') and i['receipt_checker_sha256']==digest(HERE/'check_receipt_staging.py'),'Receipt source mismatch')
        need(i['validation_only'] is True and i['simulation_authorised'] is False and x['completed'] is False and x['validation_only'] is True,'Receipt scope mismatch')
        need(len(x['archive_checksums'])==x['archive_files']==13 and len(set(x['negative_controls']))==10 and x['canonical_sha256']==x['archive_checksums']['canonical_requests.csv'],'Staging file checks mismatch')
    need(actual==expected and len(actual)==24 and r['negative_controls']==240 and r['repeated_engine_fixtures']==24,'Missing staging checks')
    need(all(r[k] is False for k in ('simulation_authorised','runtime_enabled','production_runner_executed','completed_archive_validated')) and r['experimental_simulations_executed']==r['legacy_replays_executed']==0,'Scope escaped')
    return p,{'receipt_records':24,'archive_file_hashes':312,'negative_controls':240,'report_sha256':digest(LIVE)}

def run(source,w2,archive_zip,static_only=False):
    p,stage=audit_staging();protocol=prior.check_hashes(w2)
    def frozen(n):return prior.verified_bytes(w2,{'path':n,'sha256':protocol['fingerprints'][n]})
    raw=frozen('nominal/app.py');runner_raw=frozen('runner.py');validator_raw=frozen('validator_w2.py');original_functions(raw)
    if static_only:
        return {'status':'STATIC_COMPLETED_ARCHIVE_CANDIDATE_PASS_VM_PENDING','staging_audit':stage,'source_fingerprints':len(protocol['fingerprints']),'headless_fixture_executed':False,'simulation_authorised':False}
    results=[];original=prior.run_engine_fixture
    with tempfile.TemporaryDirectory(prefix='R18_13b_archives_') as tmp:
        root=Path(tmp)
        def wrapper(sim,profile,s,c,a,raw):
            result=original(sim,profile,s,c,a,raw)
            ident={'network_id':'UM','routing_mode':'directed','scenario':s,'cell':c,'algorithm':a,'profile_sha256':sha(json.dumps(profile,sort_keys=True,separators=(',',':')).encode()),'baseline_id':profile['baseline_id'],'approval_id':'R18.9-APPROVAL-20261204','guarded_app_sha256':sim.BACKEND_SOURCE_INFO['sha256'],'wiring_script_sha256':digest(HERE/'check_engine_fixtures.py'),'completed_archive_checker_sha256':digest(Path(__file__)),'fixture_implementation_sha256':digest(HERE/'completed_archive.py'),'validation_only':True,'simulation_authorised':False}
            result2=run_case(sim,profile,s,c,a,raw,runner_raw,validator_raw,root/f'{s}__{c}__{a}',ident)
            results.append(result2);print('PASS completed technical archive:',s,c,a,flush=True);return result
        prior.run_engine_fixture=wrapper
        try:fresh=prior.run(source,w2)
        finally:prior.run_engine_fixture=original
        audit(fresh)
        for key in ('guarded_app_sha256','wiring_script_sha256','component_fixtures','bounded_engine_fixtures','scenario_checks'):need(fresh[key]==p[key],'R18.12 repeat mismatch: '+key)
        need(len(results)==24 and len({r['receipt_sha256'] for r in results})==24,'Incomplete or duplicate completed fixture receipts')
        need(len({r['canonical_sha256'] for r in results})==1,'Technical workload varied')
        # Preserve actual raw output bytes, not just hashes. ZIP is not a W4 campaign archive.
        with zipfile.ZipFile(archive_zip,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in sorted(root.rglob('*')):
                if f.is_file():z.write(f,'R18_13b_VALIDATION_ONLY/'+f.relative_to(root).as_posix())
        with zipfile.ZipFile(archive_zip) as z:need(z.testzip() is None,'Archive ZIP integrity failure')
    return {'status':'COMPLETED_TECHNICAL_ARCHIVES_PASS_EXPERIMENTS_BLOCKED','staging_audit':stage,'source_fingerprints_verified':len(protocol['fingerprints']),'completed_technical_archives':results,'negative_controls':sum(len(r['negative_controls']) for r in results),'archive_zip_sha256':digest(archive_zip),'full_environment_packages_verified':fresh['full_environment_packages_verified'],'experimental_simulations_executed':0,'legacy_replays_executed':0,'simulation_authorised':False,'runtime_enabled':False,'production_campaign_runner_executed':False}

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--source-root',type=Path,required=True);a.add_argument('--w2-root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);a.add_argument('--archives',type=Path,required=True);a.add_argument('--static-only',action='store_true');x=a.parse_args();s=x.source_root.resolve();w=x.w2_root.resolve();out=x.output.resolve();z=x.archives.resolve()
    need(out!=z and all(not p.exists() and not any(p.is_relative_to(k) for k in (s,w,HERE)) for p in (out,z)),'Unsafe output path')
    r=run(s,w,z,x.static_only)
    with out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['status']);print('Completed technical archives:',len(r.get('completed_technical_archives',[])),'| Negative controls:',r.get('negative_controls',0),'| Experimental simulations: 0');print('Output:',out)
