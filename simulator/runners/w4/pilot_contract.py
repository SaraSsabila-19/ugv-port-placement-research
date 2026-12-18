"""R18.19 pilot-only release candidate. Approval must be issued separately."""
from production_contract import *
import sys
REVIEW_HASH='cd6e6d5c9d6214d63a811f08526159e98112dbff8a96084374c058fc4150d235'
RELEASE=HERE/'PILOT_RELEASE.json'
APPROVAL_TEXT='I approve the 96 W4 pilot simulations under the R18.19 frozen pilot specification. Confirmatory simulations remain unauthorised.'
def audit_workloads():
    p=check_draft();r=read(HERE/'live_R18_18.json');need(sha(HERE/'live_R18_18.json')==REVIEW_HASH,'Live report drift')
    need(r['draft_protocol_sha256']==sha(HERE/'W4_PROTOCOL_DRAFT.json') and r['historical_replay_audit']==p['historical_replay_audit'],'Report binding')
    need(r['status']=='W4_WORKLOAD_PREFLIGHT_PASS_EXECUTION_BLOCKED' and r['experimental_simulations_executed']==0 and r['historical_replays_executed']==0 and r['w4_execution_authorised'] is False and r['production_campaign_runner_validated'] is False,'Scope')
    expected={(x['scenario'],x['seed_index']):x['canonical_sha256'] for x in read(HERE/'offline_workload_report.json')['workloads']};items=[]
    for wr in r['worker_reports']:
        need(wr['simulation_executed'] is False and wr['compiled_execution_definitions']==7,'Worker scope')
        for x in wr['jobs']:
            j=x['job'];check_job(j);need(j['phase']=='technical' and j['scenario']==wr['scenario'] and x['canonical_sha256']==expected[(j['scenario'],j['seed_index'])] and x['repeat_exact'] is True and x['placement_verified'] is True and x['requests']==150,'Workload evidence');items.append(j)
    need(sorted(items,key=lambda j:j['id'])==jobs('technical') and len(set(expected.values()))==6,'Coverage')
    return {'jobs_reconciled':48,'canonical_workloads_matched':6,'live_report_sha256':REVIEW_HASH,'draft_protocol_sha256':sha(HERE/'W4_PROTOCOL_DRAFT.json'),'experimental_simulations_executed':0}
def candidate():
    audit=audit_workloads();protocol=check_draft();paths=['pilot_contract.py','pilot_worker.py','pilot_validate.py','pilot_controller.py','test_pilot.py','controller_primitives.py','frozen_validator.py','production_worker.py','production_contract.py','W4_PROTOCOL_DRAFT.json','technical/SHA256SUMS.txt','preflight/SHA256SUMS.txt']
    paths=sorted(set(paths)|{str(q.relative_to(HERE)) for folder in ('technical','preflight') for q in (HERE/folder).rglob('*') if q.is_file()}|{'historical_seed_registry.json','offline_workload_report.json','live_R18_18.json','REPLAY_PLAN.json','replay_report.json','R18_17_Historical_Replay_APPROVAL.json','test_contract.py','check_preflight.py'})
    need(sha(HERE/'frozen_validator.py')==read(HERE/'preflight/historical/protocol.json')['fingerprints']['validator_w2.py'],'Frozen validator hash')
    return {'status':'PILOT_CANDIDATE_APPROVAL_REQUIRED','audit':audit,'jobs':jobs('pilot'),'job_count':96,'seed_count':4,'confirmatory_authorised':False,'pilot_approval_required':True,'confirmatory_jobs_proposed':3072,'pilot_excluded_from_inference':True,'protocol':protocol,'implementation_sha256':{p:sha(HERE/p) for p in paths},'timeout_wall_s':900,'disk_reserve_bytes':5*1024**3,'initial_free_bytes':8*1024**3,'capacity_projection_buffer':1.25,'max_sim_s':14400,'workspace_name':'R18_19_W4_PILOT_V1','failure_policy':'Halt and preserve any incomplete attempt; never automatically retry. Revalidate committed prefix before continuing.','approval_statement':APPROVAL_TEXT}
def verify_release():
    need(sys.flags.optimize==0 and sys.dont_write_bytecode,'Use -B without optimisation')
    r=read(RELEASE);need(r==candidate(),'Release drift');return r
def expected_approval():
    return {'kind':'R18.19_PILOT_ONLY_APPROVAL','release_sha256':sha(RELEASE),'statement':APPROVAL_TEXT,'pilot_authorised':True,'confirmatory_authorised':False,'jobs_sha256':hashlib.sha256(canon(jobs('pilot'))).hexdigest(),'job_count':96}
def approve(path):
    verify_release();need(path.is_file() and not path.is_symlink(),'Separate pilot approval missing');need(read(path)==expected_approval(),'Wrong pilot approval or scope');return sha(path)
def pilot_job(j):
    check_job(j);need(j['phase']=='pilot' and j['validation_only'] is False,'Pilot only')
