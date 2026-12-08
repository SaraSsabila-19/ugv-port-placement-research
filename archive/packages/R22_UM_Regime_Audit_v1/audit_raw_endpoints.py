"""Read-only independent endpoint extraction. No simulator imports or launches."""
import argparse,csv,fcntl,hashlib,json,math,statistics,re
from pathlib import Path
from collections import defaultdict,Counter
HERE=Path(__file__).resolve().parent

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    need(p.is_file() and not p.is_symlink(),f'Not a regular file: {p}')
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def rows(p):
    with p.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def close(a,b):return math.isclose(a,b,rel_tol=0,abs_tol=1e-10)
def endpoints(q,j,run):
    need(len(q)==150 and sorted(int(x['request_id']) for x in q)==list(range(1,151)),'Request coverage')
    for x in q:
        need(x['run_id']==run and x['algorithm']==j['algorithm'] and x['scenario']=='S4' and int(x['trial_seed'])==j['seed'] and int(x['trial_index'])==j['seed_index'],'Request identity')
        need(x['request_completed'] in ('0','1'),'Completion flag')
        if x['request_completed']=='1':need(x['completion_status']=='completed' and not x['failure_reason'],'Completed status')
        else:need(x['completion_status']=='uncompleted' and bool(x['failure_reason']),'Unserved status')
    return sum(x['request_completed']=='1' for x in q)
def audit(root,out):
    ref=read(HERE/'offline_audit.json');a=read(HERE/'analysis_frozen.json');release=read(HERE/'CONFIRM_RELEASE.json');completion=read(HERE/'completion_frozen.json');jobs=release['jobs']
    for p,k in [('analysis_frozen.json','analysis_sha256'),('completion_frozen.json','completion_sha256'),('CONFIRM_RELEASE.json','release_sha256')]:need(sha(HERE/p)==ref[k],f'Frozen {p} drift')
    need(not out.exists() and not out.is_relative_to(root) and not out.is_relative_to(HERE),'Output must be new, outside evidence roots')
    with (root/'controller.lock').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        need(sha(root/'confirmatory_report.json')==ref['completion_sha256'],'Completion report drift');need(not list((root/'attempts').iterdir()),'Unresolved attempts')
        plan=read(root/'plan.json');ph=sha(root/'plan.json');need(plan['jobs']==jobs and plan['release_sha256']==ref['release_sha256'] and plan['approval_sha256']==completion['approval_sha256'] and plan['pilot_only'] is False,'Plan drift')
        dirs=sorted((root/'commits').iterdir());need(len(dirs)==len(jobs)==3072,'Commit coverage');matched={};records=[];nfiles=0;groups=defaultdict(list);conditions=defaultdict(list)
        for d,j in zip(dirs,jobs):
            jid=j['id'];need(d.name==jid and d.is_dir() and not d.is_symlink(),'Commit identity');rp=d/'controller_receipt.json';need(sha(rp)==completion['receipt_sha256'][jid],'Receipt drift');rec=read(rp);need(rec['kind']=='W4_CONFIRMATORY_COMPLETION' and rec['job']==j and rec['plan_sha256']==ph and rec['pilot_only'] is False and rec['confirmatory_completion'] is True,'Receipt identity')
            found={}
            for f in d.rglob('*'):
                need(not f.is_symlink() and (f.is_dir() or f.is_file()),'Unexpected file type')
                if f.is_file() and f!=rp:found[f.relative_to(d).as_posix()]=sha(f)
            need(found==rec['files'],'Raw payload drift '+jid);nfiles+=len(found)
            run='W4-CONFIRMATORY-'+jid;folder=d/j['scenario']/'results'/run
            q=rows(folder/'request_results.csv');n=endpoints(q,j,run);u=150-n;w=sha(folder/'canonical_requests.csv');need(w==sha(d/'canonical_expected.csv'),'Canonical mismatch');core=read(d/'scientific_record.json');need(core['completed_requests']==n and core['unserved_requests']==u and core['canonical_sha256']==w,'Scientific record mismatch');su=rows(folder/'run_summary.csv');need(len(su)==1 and int(su[0]['completed_requests'])==n and int(su[0]['uncompleted_requests'])==u and int(su[0]['spawned_requests'])==150,'Summary mismatch')
            key=(j['seed_index'],j['scenario']);need(matched.setdefault(key,w)==w,'Matched workload mismatch');y=100*u/150;groups[j['seed_index'],j['cell']].append(y);conditions[j['scenario']+'|'+j['cell']+'|'+j['algorithm']].append(y);records.append({'job_id':jid,'seed_index':j['seed_index'],'seed':j['seed'],'scenario':j['scenario'],'cell':j['cell'],'algorithm':j['algorithm'],'completed_requests':n,'unserved_requests':u,'canonical_sha256':w,'receipt_sha256':completion['receipt_sha256'][jid]})
            if len(records)%256==0:print(f'Verified {len(records)}/3072',flush=True)
        need(len(matched)==len(set(matched.values()))==384,'Distinct workloads');need(len(groups)==512 and all(len(v)==6 for v in groups.values()),'Seed cells');need(set(conditions)==set(a['scenario_cell_algorithm_means']) and all(len(v)==128 and close(statistics.mean(v),a['scenario_cell_algorithm_means'][k]) for k,v in conditions.items()),'Condition means mismatch')
        for x in a['seed_contrasts']:
            i=x['seed_index'];m={k:statistics.mean(groups[i,k]) for k in a['absolute_cell_means']};e=m['A_balanced']-m['A'];u=m['A_balanced_unequal_fleet']-m['A_proportional'];need(close(e,x['equal_fleet']) and close(u,x['unequal_fleet']) and close(u-e,x['interaction']),'Seed contrast mismatch')
        for k,v in a['absolute_cell_means'].items():need(close(statistics.mean(statistics.mean(groups[i,k]) for i in range(128)),v),'Cell mean mismatch')
        out.mkdir();table=out/'w4_job_endpoints.csv'
        with table.open('x',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
        report={'status':'W4_RAW_ENDPOINTS_RECONCILED','completion_sha256':ref['completion_sha256'],'analysis_sha256':ref['analysis_sha256'],'release_sha256':ref['release_sha256'],'jobs':len(records),'receipt_hashes_verified':len(records),'raw_payload_hashes_verified':nfiles,'request_rows':150*len(records),'unserved_requests':sum(x['unserved_requests'] for x in records),'completed_requests':sum(x['completed_requests'] for x in records),'matched_workloads':len(matched),'seed_contrasts_verified':128,'condition_means_verified':24,'cell_means_verified':4,'endpoint_csv_sha256':sha(table),'new_simulations':0,'pilot_included':False}
        with (out/'audit.json').open('x') as f:json.dump(report,f,indent=2,sort_keys=True);f.write('\n')
        print(json.dumps(report,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,required=True);p.add_argument('--output',type=Path,required=True);x=p.parse_args();audit(x.workspace.resolve(strict=True),x.output.resolve())
