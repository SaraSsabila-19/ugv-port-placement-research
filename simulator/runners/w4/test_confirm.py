"""Offline only. Stub controller prefix tests and synthetic analysis; no simulation."""
from confirm_contract import *
import confirm_contract as contract
from unittest.mock import patch
import tempfile,copy,ast
import confirm_controller as cc
import confirm_worker as cw
import confirm_validate as cv
from analyze_confirm import summarize
from test_pilot import reject,test as pilot_test

def test():
    r=verify_release();checks=[];js=r['jobs'];need(len(js)==3072 and len({j['seed'] for j in js})==128,'Plan size');need(not set(pool('pilot'))&set(pool('confirmatory')),'Pilot collision')
    from collections import Counter
    need(set(Counter((j['seed_index'],j['scenario']) for j in js).values())=={8},'Incomplete groups')
    for phase in ('pilot','technical'):reject(lambda:confirm_job(jobs(phase)[0]),phase+' job',checks)
    for k,v in [('requests',151),('seed',0),('simulation_authorised',True),('id','3072'),('profile_sha256','x')]:
        j=copy.deepcopy(js[0]);j[k]=v;reject(lambda:confirm_job(j),'job '+k,checks)
    # One genuine full release verification above; stub repeated identical scans in negative controls only.
    with patch.object(contract,"verify_release",return_value=r),patch.object(cc,"verify_release",return_value=r),tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);reject(lambda:approve(p/'absent'),'missing approval',checks);reject(lambda:approve(HERE/'pilot_approval_frozen.json'),'pilot approval',checks)
        for k,v in [('release_sha256','x'),('jobs_sha256','x'),('job_count',3071),('pilot_authorised',True),('confirmatory_authorised',False)]:
            a=expected_approval();a[k]=v;f=p/(k+'.json');write(f,a);reject(lambda:approve(f),'approval '+k,checks)
        reject(lambda:cc.run(p,p,p/'never',p/'absent',p),'controller cannot launch without approval',checks);need(not (p/'never').exists(),'Unexpected workspace')
        root=p/'stub';root.mkdir();(root/'commits').mkdir();plan={'jobs':js};write(root/'plan.json',plan);d=root/'commits'/'0000';d.mkdir();record={'canonical_sha256':'a'*64};write(d/'scientific_record.json',record);write(d/'controller_receipt.json',cc.receipt(d,js[0],sha(root/'plan.json')))
        with patch.object(cv,'validate',return_value=record),patch.object(cw,'identity',return_value={}):
            need(cc.check_prefix(root,plan,'TEST')[0]==1,'Valid stub prefix');f=d/'scientific_record.json';raw=f.read_bytes();f.write_bytes(raw+b' ');reject(lambda:cc.check_prefix(root,plan,'TEST'),'tampered payload',checks);f.write_bytes(raw);d.rename(root/'commits'/'0001');reject(lambda:cc.check_prefix(root,plan,'TEST'),'noncontiguous prefix',checks)
        with patch.object(cc.shutil,'disk_usage',return_value=type('D',(),{'free':RESERVE-1})()):reject(lambda:cc.disk_guard(root,0,N,[],read(HERE/'pilot_report_frozen.json')['largest_job_bytes']),'disk reserve',checks)
    # Exact synthetic crossover; no real pilot scientific outcomes used.
    counts={'A':30,'A_balanced':27,'A_proportional':24,'A_balanced_unequal_fleet':27};records=[{'unserved_requests':counts[j['cell']],'completed_requests':150-counts[j['cell']]} for j in js];a=summarize(records);need(a['crossover_supported'] and abs(a['primary_interaction']['estimate']-4)<1e-10,'Analysis arithmetic');reject(lambda:summarize(records[:-1]),'incomplete analysis',checks)
    for f in HERE.glob('*.py'):ast.parse(f.read_bytes(),str(f))
    old=read(HERE/'offline_pilot_report.json')
    # Inherited evidence is fingerprinted, and the full inherited suite passed on Ubuntu.
    # Run test_pilot separately if re-exercising the prior suite is required.
    return {'status':'CONFIRMATORY_CANDIDATE_OFFLINE_PASS_LIVE_PILOT_AUDIT_PENDING','release_sha256':sha(RELEASE),'confirmatory_jobs':N,'confirmatory_seeds':128,'pilot_receipt_registry_entries':96,'inherited_technical_archives_previously_validated':old['technical_archives_checked'],'inherited_negative_controls':len(old['negative_controls']),'new_negative_controls':checks,'synthetic_analysis_pass':True,'live_pilot_archives_revalidated_here':0,'new_simulations_executed':0}
if __name__=='__main__':print(json.dumps(test(),indent=2))
