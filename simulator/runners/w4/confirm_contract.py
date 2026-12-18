"""R18.20 candidate; separate confirmatory-only authorization required."""
from production_contract import *
import sys
import pilot_contract as pc
RELEASE=HERE/'CONFIRM_RELEASE.json'
REPORT_SHA='21986c89b870d871b3552ebd43ed724d86047db2798ea8921af3abdfa701eea1'
APPROVAL_TEXT='I approve the 3072 W4 confirmatory simulations under the R18.20 frozen confirmatory specification. Pilot results remain excluded from inference.'
RESERVE=5*2**30+64*2**20
N=3072

def pilot_report():
    r=read(HERE/'pilot_report_frozen.json');need(sha(HERE/'pilot_report_frozen.json')==REPORT_SHA,'Pilot report drift')
    need(r['release_sha256']==sha(pc.RELEASE) and r['approval_sha256']==pc.approve(HERE/'pilot_approval_frozen.json'),'Pilot release/approval binding')
    need(r['status']=='W4_PILOT_COMPLETED_CONFIRMATORY_BLOCKED' and r['pilot_jobs']==96 and r['pilot_seeds']==4 and r['matched_workloads']==12 and r['pilot_excluded_from_inference'] is True and r['confirmatory_authorised'] is False and r['confirmatory_jobs_executed']==0,'Pilot scope/completeness')
    h=r['receipt_sha256'];need(set(h)=={f'{i:04d}' for i in range(96)} and len(set(h.values()))==96 and all(re.fullmatch('[a-f0-9]{64}',v) for v in h.values()),'Pilot receipt registry')
    need(r['projected_confirmatory_bytes_uncompressed_with_25pct_buffer']==math.ceil(r['pilot_allocated_bytes']/96*N*1.25) and r['uncompressed_capacity_gate_pass'] is True and r['free_bytes']>=RESERVE+math.ceil(r['largest_job_bytes']*N*1.25),'Pilot capacity')
    return r

def candidate():
    r=pilot_report();p=check_draft();js=jobs('confirmatory');need(len(js)==N and len({j['seed'] for j in js})==128,'Confirmatory schedule')
    # Freeze every inherited implementation file in the pilot manifest, plus new code/evidence.
    names={line.split('  ',1)[1].removeprefix('./') for line in (HERE/'SHA256SUMS_R18_19.txt').read_text().splitlines() if line.strip()}
    names.update(('SHA256SUMS_R18_19.txt','pilot_report_frozen.json','pilot_approval_frozen.json','confirm_contract.py','confirm_worker.py','confirm_validate.py','confirm_controller.py','audit_pilot.py','test_confirm.py','analyze_confirm.py'))
    return {'status':'CONFIRMATORY_CANDIDATE_APPROVAL_REQUIRED','pilot_report_sha256':REPORT_SHA,'pilot_release_sha256':sha(pc.RELEASE),'pilot_approval_sha256':r['approval_sha256'],'protocol':p,'jobs':js,'jobs_sha256':hashlib.sha256(canon(js)).hexdigest(),'job_count':N,'seed_count':128,'pilot_excluded_from_inference':True,'confirmatory_approval_required':True,'pilot_execution_authorised_by_this_release':False,'workspace_name':'R18_20_W4_CONFIRMATORY_V1','timeout_wall_s':900,'disk_reserve_bytes':RESERVE,'initial_free_bytes':RESERVE+math.ceil(r['largest_job_bytes']*N*1.25),'capacity_projection_buffer':1.25,'max_sim_s':14400,'failure_policy':'Halt and preserve any incomplete attempt; no automatic retries or exclusions. All 3072 jobs required. Revalidate committed prefix before resuming.','approval_statement':APPROVAL_TEXT,'implementation_sha256':{n:sha(HERE/n) for n in sorted(names)}}

def verify_release():
    need(sys.flags.optimize==0 and sys.dont_write_bytecode,'Use -B without optimisation');r=read(RELEASE);need(r==candidate(),'Confirmatory release drift');return r

def expected_approval():
    return {'kind':'R18.20_CONFIRMATORY_ONLY_APPROVAL','release_sha256':sha(RELEASE),'statement':APPROVAL_TEXT,'confirmatory_authorised':True,'pilot_authorised':False,'jobs_sha256':hashlib.sha256(canon(jobs('confirmatory'))).hexdigest(),'job_count':N}

def approve(path):
    verify_release();need(path.is_file() and not path.is_symlink(),'Separate confirmatory approval missing');need(read(path)==expected_approval(),'Wrong confirmatory approval or scope');return sha(path)

def confirm_job(j):
    check_job(j);need(j['phase']=='confirmatory' and j['validation_only'] is False,'Confirmatory only')
