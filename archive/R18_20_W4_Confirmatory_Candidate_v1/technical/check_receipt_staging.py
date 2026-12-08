"""R18.13: repeat frozen R18.12 and exercise production staging, not campaign runner."""
import argparse, hashlib, json, sys
from pathlib import Path
from collections import Counter
import check_engine_fixtures as prior
from receipt_staging import live_stage, need, sha
HERE=Path(__file__).resolve().parent
LIVE=HERE/'evidence/live_R18_12.json'

def audit(report):
    need(report['status']=='BOUNDED_ENGINE_FIXTURES_PASS_EXPERIMENTS_BLOCKED' and report['source_fingerprints_verified']==26 and report['full_environment_packages_verified']==43,'R18.12 scope mismatch')
    need(not report['simulation_authorised'] and not report['runtime_enabled'] and report['experimental_simulations_executed']==report['legacy_replays_executed']==0,'Authorisation mismatch')
    f=report['bounded_engine_fixtures'];keys={(x['scenario'],x['cell'],x['algorithm']) for x in f};expected={(s,c,a) for s in ('nominal','academic','hostel') for c in ('A','A_balanced','A_proportional','A_balanced_unequal_fleet') for a in ('greedy','hungarian')}
    need(len(f)==24 and keys==expected,'Fixture matrix incomplete')
    need(all(x['completed']==x['manual_requests']==x['assignment_csv_rows']==x['request_csv_rows']==1 and x['settled'] and 0<x['ticks']<=x['max_ticks']==4000 and x['minimum_soc_Wh']>=1800 and x['peak_grants']<=6 and x['max_leg_energy_error_Wh']<1e-5 for x in f),'Fixture invariant failure')
    return {'fixtures':24,'requests_completed':sum(x['completed'] for x in f),'legs':sum(x['leg_count'] for x in f),'max_energy_error_Wh':max(x['max_leg_energy_error_Wh'] for x in f),'minimum_soc_Wh':min(x['minimum_soc_Wh'] for x in f),'peak_grants':dict(Counter(str(x['peak_grants']) for x in f))}

def run(source,w2):
    old=json.loads(LIVE.read_bytes());summary=audit(old)
    need(old['wiring_script_sha256']==sha((HERE/'check_engine_fixtures.py').read_bytes()),'Prior checker hash mismatch')
    protocol=prior.check_hashes(w2);runner_raw=prior.verified_bytes(w2,{'path':'runner.py','sha256':protocol['fingerprints']['runner.py']})
    stages=[];original=prior.run_engine_fixture
    def wrapped(sim,profile,s,c,a,raw):
        result=original(sim,profile,s,c,a,raw)
        ph=sha(json.dumps(profile,sort_keys=True,separators=(',',':')).encode())
        stages.append(live_stage(sim,profile,s,c,a,raw,runner_raw,ph,old['wiring_script_sha256']))
        return result
    prior.run_engine_fixture=wrapped
    try: fresh=prior.run(source,w2)
    finally: prior.run_engine_fixture=original
    audit(fresh)
    for key in ('guarded_app_sha256','wiring_script_sha256','component_fixtures','bounded_engine_fixtures','scenario_checks'):
        need(fresh[key]==old[key],'R18.12 repeat differs: '+key)
    need(len(stages)==24,'Missing staging receipts')
    for s in ('nominal','academic','hostel'):
        need(len({r['canonical_sha256'] for r in stages if r['identity']['scenario']==s})==1,'Fixture workload differs')
    return {'status':'STAGING_RECEIPTS_PASS_EXPERIMENTS_BLOCKED','prior_report_sha256':sha(LIVE.read_bytes()),'prior_audit':summary,'repeated_engine_fixtures':24,'staging_receipts':stages,'negative_controls':sum(len(x['negative_controls']) for x in stages),'experimental_simulations_executed':0,'legacy_replays_executed':0,'simulation_authorised':False,'runtime_enabled':False,'production_runner_executed':False,'completed_archive_validated':False,'temporary_archives_removed':True}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source-root',required=True,type=Path);p.add_argument('--w2-root',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();source=a.source_root.resolve();w2=a.w2_root.resolve();out=a.output.resolve();need(not out.exists() and not any(out.is_relative_to(x) for x in (source,w2,HERE)),'Unsafe output path');r=run(source,w2)
    with out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['status']);print('Staging receipts:',len(r['staging_receipts']),'| Negative controls:',r['negative_controls'],'| Experimental simulations: 0');print('Output:',out)
