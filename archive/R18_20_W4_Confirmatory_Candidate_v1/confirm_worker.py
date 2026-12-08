"""One confirmatory job, accessible only through the separately approved controller."""
from confirm_contract import *
import argparse,os,fcntl,logging
import production_worker as backend
from confirm_validate import validate, original_check, GUARDED

def identity(j,approval_hash):
    return {'job':j,'release_sha256':sha(RELEASE),'approval_sha256':approval_hash,'effective_implementation':read(RELEASE)['implementation_sha256'],'original_app_sha256':'2bd9209e6c71249d45aef4984566b5df9c2756ced7882990eb08fbc2a4842705','guarded_app_sha256':GUARDED,'routing_mode':'directed','network':'UM','phase':'confirmatory','pilot_only':False,'confirmatory_authorised':True}
def run(source,w2,case,j,approval):
    ah=approve(approval);confirm_job(j);need(os.environ.get('R1820_CONTROLLER_PID')==str(os.getppid()),'Controller-only worker')
    fd=int(os.environ['R1820_LOCK_FD']);need(os.fstat(fd).st_ino==(case.parent.parent/'controller.lock').stat().st_ino,'Wrong controller lock');fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    need(case.parent.name=='attempts' and case.parent.parent==(Path.home()/'Downloads'/read(RELEASE)['workspace_name']).resolve() and case.name.startswith(j['id']+'-'),'Wrong worker location')
    need(read(case/'attempt.json')['job']==j,'Attempt identity')
    logging.disable(logging.INFO)
    sim,p,raw,_,protocol,b=backend.prepare(source,w2,case,j);ident=identity(j,ah);need(hashlib.sha256(raw).hexdigest()==ident['original_app_sha256'],'Original source binding')
    canonical,h=backend.workload(sim,j);again,h2=backend.workload(sim,j);need(canonical==again and h==h2,'Workload not repeatable');(case/'canonical_expected.csv').write_bytes(canonical)
    original=sim.build_run_settings
    def settings(*args,**kwargs):
        r=original(*args,**kwargs);r['network_validation']=ident;return r
    sim.build_run_settings=settings
    # Restore exactly the seven definitions already compiled in R18.18.
    # Do not restore scheduler, GUI or batch entry points.
    for name,code in backend.original_functions(raw).items():
        local={};exec(code,vars(sim),local)
        if name=='run_headless':headless=local[name]
        else:setattr(sim,name,local[name])
    for name,code in backend.extract_methods(raw).items():
        local={};exec(code,vars(sim),local);setattr(sim.SharedRideEngine,name,local[name])
    result=headless('S4',j['algorithm'],j['seed_index'],max_sim_s=14400.,flush_every=200,record_velocity=False)
    folder=case/j['scenario']/'results'/backend.run_id(j);need(result['status']=='completed' and Path(result['results_dir']).resolve()==folder.resolve(),'Confirmatory job did not settle')
    write(case/'validation_source_expectation.json',{'original_source_sha256':{'app.py':GUARDED}})
    original_check(case,folder,j,p,sim=sim);rec=validate(case,j,ident);write(case/'scientific_record.json',rec)
    backend.startup.check_hashes(w2)
    for spec in b['original_source'].values():backend.startup.verified_bytes(source,spec)
    print('PASS confirmatory worker',j['id'],flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--source-root',type=Path,required=True);a.add_argument('--w2-root',type=Path,required=True);a.add_argument('--case',type=Path,required=True);a.add_argument('--job-id',required=True);a.add_argument('--approval',type=Path,required=True);x=a.parse_args();matches=[j for j in jobs('confirmatory') if j['id']==x.job_id];need(len(matches)==1,'Unknown confirmatory job');run(x.source_root.resolve(strict=True),x.w2_root.resolve(strict=True),x.case.resolve(strict=True),matches[0],x.approval.resolve(strict=True))
