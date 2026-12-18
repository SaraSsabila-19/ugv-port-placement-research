"""Prospectively specified matched-seed analysis; only complete confirmatory campaign."""
from confirm_contract import *
from statistics import mean,stdev
from scipy.stats import t
import argparse,fcntl

def summarize(records):
    js=jobs('confirmatory');need(len(records)==N,'All confirmatory jobs required')
    groups={};by_condition={}
    for j,r in zip(js,records):
        n=r['unserved_requests'];need(type(n) is int and 0<=n<=150 and r['completed_requests']==150-n,'Invalid request totals')
        y=100*n/150;groups.setdefault((j['seed_index'],j['cell']),[]).append(y);by_condition.setdefault((j['scenario'],j['cell'],j['algorithm']),[]).append(y)
    need(len(groups)==128*4 and all(len(v)==6 for v in groups.values()),'Incomplete matched cells')
    c={cell:[mean(groups[i,cell]) for i in range(128)] for cell in CELLS}
    eq=[b-a for a,b in zip(c['A'],c['A_balanced'])];un=[b-a for a,b in zip(c['A_proportional'],c['A_balanced_unequal_fleet'])];interaction=[u-e for u,e in zip(un,eq)]
    def interval(xs,level):
        n=len(xs);m=mean(xs);sd=stdev(xs);half=float(t.ppf((1+level)/2,n-1))*sd/math.sqrt(n);lo=m-half;hi=m+half
        return {'n':n,'estimate':m,'sd':sd,'confidence_level':level,'lower':lo,'upper':hi,'decision':'positive' if lo>0 else 'negative' if hi<0 else 'inconclusive'}
    primary=interval(interaction,.95);a=interval(eq,.975);b=interval(un,.975)
    return {'independent_seed_blocks':128,'endpoint':'unserved requests per 100','primary_interaction':primary,'secondary_equal_fleet_balancing':a,'secondary_unequal_fleet_balancing':b,'crossover_supported':a['upper']<0 and b['lower']>0,'absolute_cell_means':{k:mean(v) for k,v in c.items()},'scenario_cell_algorithm_means':{'|'.join(k):mean(v) for k,v in by_condition.items()},'pilot_included':False,'seed_contrasts':[{'seed_index':i,'seed':seed('confirmatory',i),'equal_fleet':eq[i],'unequal_fleet':un[i],'interaction':interaction[i]} for i in range(128)]}

def analyze(root,approval,out):
    from confirm_controller import check_prefix
    r=verify_release();ah=approve(approval);need(root==(Path.home()/'Downloads'/r['workspace_name']).resolve(),'Wrong confirmatory workspace');need(not out.is_relative_to(root) and not out.is_relative_to(HERE),'Output must be outside campaign/package')
    with (root/'controller.lock').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB);need(not list((root/'attempts').iterdir()),'Unresolved attempt')
        p=read(root/'plan.json');need(p['release_sha256']==sha(RELEASE) and p['approval_sha256']==ah and p['jobs']==r['jobs'] and p['pilot_only'] is False,'Plan drift')
        completion=read(root/'confirmatory_report.json');need(completion['status']=='W4_CONFIRMATORY_COMPLETED' and completion['release_sha256']==sha(RELEASE) and completion['approval_sha256']==ah and completion['confirmatory_jobs']==N and completion['pilot_excluded_from_inference'] is True,'Completion gate')
        n,matched=check_prefix(root,p,ah);need(n==N and len(matched)==384 and len(set(matched.values()))==384,'Incomplete campaign');dirs=sorted((root/'commits').iterdir());need({d.name:sha(d/'controller_receipt.json') for d in dirs}==completion['receipt_sha256'],'Completion fingerprint mismatch')
        result=summarize([read(d/'scientific_record.json') for d in dirs]);result.update(status='CONFIRMATORY_ANALYSIS_COMPLETE',release_sha256=sha(RELEASE),completion_report_sha256=sha(root/'confirmatory_report.json'));write(out,result)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--workspace',type=Path,required=True);a.add_argument('--approval',type=Path,required=True);a.add_argument('--output',type=Path,required=True);x=a.parse_args();analyze(x.workspace.resolve(strict=True),x.approval.resolve(strict=True),x.output.resolve())
