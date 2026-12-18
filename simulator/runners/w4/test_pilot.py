"""Offline tests only; no approval is emitted and no engine is invoked."""
from pilot_contract import *
from pilot_validate import ledger,original_check
import tempfile,zipfile,copy,ast

def reject(fn,label,checks):
    try:fn()
    except (RuntimeError,AssertionError,ValueError,KeyError,FileNotFoundError):checks.append(label)
    else:raise RuntimeError('Negative control accepted: '+label)
def test(archive):
    r=verify_release(); checks=[]; need(len(r['jobs'])==96 and len({j['seed'] for j in r['jobs']})==4,'Pilot schedule')
    for j in r['jobs']:pilot_job(j)
    for phase in ('technical','confirmatory'):reject(lambda:pilot_job(jobs(phase)[0]),phase+' phase',checks)
    j=copy.deepcopy(r['jobs'][0]);j['requests']=151;reject(lambda:pilot_job(j),'wrong count',checks)
    j=copy.deepcopy(r['jobs'][0]);j['seed']=0;reject(lambda:pilot_job(j),'wrong seed',checks)
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);reject(lambda:approve(p/'missing.json'),'missing approval',checks)
        for n,value in [('release_sha256','0'*64),('confirmatory_authorised',True),('pilot_authorised',False),('job_count',97),('jobs_sha256','0'*64)]:
            # Deliberately invalid approval records only, never a valid approval file.
            a=expected_approval();a[n]=value;path=p/(n+'.json');write(path,a);reject(lambda:approve(path),'wrong '+n,checks)
        need(sha(archive)=='c2b7529dc19ce738e3da61f8c2461c109ac4012f614d88993ac4765deb9d9591','Technical evidence ZIP drift')
        total=0
        with zipfile.ZipFile(archive) as z:
            need(z.testzip() is None,'Bad evidence CRC');z.extractall(p)
        for folder in sorted(p.glob('R18_13b_VALIDATION_ONLY/*/*/results/*')):
            scenario=folder.parent.parent.name;cell,algorithm=folder.parents[2].name[len(scenario)+2:].rsplit('__',1);prof=profile({'scenario':scenario,'cell':cell});case=folder.parents[2];j={'scenario':scenario,'cell':cell,'algorithm':algorithm};
            record=ledger(folder,prof,1,101,0,algorithm,folder.name,1200.);o=original_check(case,folder,j,prof,count=1,seed_index=0,seed_pool=[101]);need(record['completed_requests']==o['completed_requests']==1,'Historical technical validator mismatch');total+=1
            if total==1:
                path=folder/'headless_status.json';raw=path.read_bytes();obj=read(path);obj['status']='failed';path.write_bytes(canon(obj));reject(lambda:ledger(folder,prof,1,101,0,algorithm,folder.name,1200.),'failed completion status',checks);path.write_bytes(raw)
                path=folder/'canonical_requests.csv';raw=path.read_bytes();path.write_bytes(raw+b'\n');reject(lambda:ledger(folder,prof,1,101,0,algorithm,folder.name,1200.),'changed demand bytes',checks);path.write_bytes(raw)
        need(total==24,'Incomplete technical archive tests')
    # Actual pilot receipt/prefix logic with a deliberately stubbed scientific validator.
    from unittest.mock import patch
    import pilot_controller as controller
    import pilot_validate
    import pilot_worker
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);(root/'commits').mkdir();plan={'jobs':r['jobs']};write(root/'plan.json',plan);j=r['jobs'][0]
        d=root/'commits'/'0000';d.mkdir();record={'canonical_sha256':'a'*64};write(d/'scientific_record.json',record)
        write(d/'controller_receipt.json',controller.receipt(d,j,sha(root/'plan.json')))
        with patch.object(pilot_validate,'validate',return_value=record),patch.object(pilot_worker,'identity',return_value={}):
            need(controller.check_prefix(root,plan,'TEST')[0]==1,'Valid committed prefix')
            f=d/'scientific_record.json';raw=f.read_bytes();f.write_bytes(raw+b' ');reject(lambda:controller.check_prefix(root,plan,'TEST'),'tampered committed payload',checks);f.write_bytes(raw)
            d.rename(root/'commits'/'0001');reject(lambda:controller.check_prefix(root,plan,'TEST'),'noncontiguous committed prefix',checks)
        reject(lambda:controller.run(root,root,root/'never-created',root/'missing.json'),'controller cannot launch without approval',checks);need(not (root/'never-created').exists(),'Unauthorised workspace created')
    for f in HERE.glob('*.py'):ast.parse(f.read_bytes(),str(f))
    return {'status':'PILOT_CANDIDATE_OFFLINE_PASS_APPROVAL_REQUIRED','release_sha256':sha(RELEASE),'technical_archives_checked':total,'negative_controls':checks,'pilot_jobs':96,'pilot_seeds':4,'pilot_simulations_executed':0,'confirmatory_simulations_executed':0,'live_pilot_worker_validated':False}
if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser();a.add_argument('--archives',type=Path,required=True);x=a.parse_args();print(json.dumps(test(x.archives),indent=2))
