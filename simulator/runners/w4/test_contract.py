import copy,sys
from collections import Counter
from production_contract import *

def run():
    p=check_draft();need(p['job_counts']=={'technical':48,'pilot':96,'confirmatory':3072},'Wrong counts');tests=[]
    for phase in SIZES:
        js=jobs(phase);need(len({j['id'] for j in js})==len(js),'Duplicate ID');need(set(Counter((j['seed_index'],j['scenario']) for j in js).values())=={8},'Incomplete scenario block');need(set(Counter(j['seed_index'] for j in js).values())=={24},'Incomplete matched seed block');need(all(j['simulation_authorised'] is False for j in js),'Authorisation drift');check_job(js[0]);check_job(js[-1]);
    j=jobs('technical')[0]
    def reject(name,fn):
        try:fn()
        except RuntimeError:tests.append(name)
        else:raise RuntimeError('Rejected control accepted: '+name)
    for key,value in [('network_id','UTP'),('phase','pilot'),('seed',101),('seed_index',1),('requests',151),('initial_soc',.5),('model','E3'),('algorithm','foreign'),('profile_sha256','0'*64),('simulation_authorised',True),('validation_only',False),('id','9999')]:reject(key,lambda key=key,value=value:check_job({**j,key:value}))
    reject('historical replay approval cannot enable W4',lambda:execution_gate(read(HERE/'R18_17_Historical_Replay_APPROVAL.json')))
    reject('pilot execution blocked',lambda:execution_gate(jobs('pilot')[0]));reject('confirmatory execution blocked',lambda:execution_gate(jobs('confirmatory')[0]))
    return {'status':'DRAFT_PROTOCOL_CONTRACT_PASS_EXECUTION_BLOCKED','draft_sha256':sha(HERE/'W4_PROTOCOL_DRAFT.json'),'historical_seed_count':p['historical_seeds_checked'],'job_counts':p['job_counts'],'negative_controls':tests,'experimental_simulations_executed':0}
if __name__=='__main__':print(json.dumps(run(),indent=2))
