"""Retrospective analysis of frozen W5 endpoint data; never runs simulations."""
import argparse, hashlib, json, itertools
from pathlib import Path
import numpy as np
import pandas as pd

KEYS=['stage','network','scenario','algorithm','requests','soc','seed','seed_index','fleet_id','policy']
ALIGN={'F0':'P0','Fplus':'Pplus','Fminus':'Pminus'}
METRICS=['loss_pp','wait_s','grid_Wh','battery_Wh','shutdowns','queue_s','grants']
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--input',type=Path,default=Path(__file__).parent); ap.add_argument('--output',type=Path,default=Path(__file__).parent); a=ap.parse_args(); a.output.mkdir(parents=True,exist_ok=True)
    src=a.input; out=a.output
    epath=src/'endpoint_table.json'; mpath=src/'W5_MECHANISM_PER_RUN.csv'; acceptance=src/'W5_FINAL_ACCEPTANCE_REPORT.json'
    acc=json.loads(acceptance.read_text()); need(sha(epath)==acc['endpoint_table_sha256'],'endpoint fingerprint mismatch')
    rows=json.loads(epath.read_text()); d=pd.read_csv(mpath); need(len(rows)==len(d)==7248 and d.id.is_unique,'coverage')
    rr={r['id']:r for r in rows}; need(len(rr)==7248 and set(rr)==set(d.id),'identity mismatch')
    for r in d.itertuples(index=False):
        x=rr[r.id]; j=x['job']; need(x['archive_validated'] and not x['synthetic'],'scope')
        need(all(getattr(r,k)==j[k] for k in KEYS),'job factor mismatch')
        need(r.port_id==j['port_id'] and abs(r.loss_pp-100*x['unserved_requests']/j['requests'])<1e-10,'endpoint mismatch')
    blocks=[]
    for key,g in d.groupby(KEYS,sort=True):
        k=dict(zip(KEYS,key)); st=k['stage']; f=k['fleet_id']; p=ALIGN[f]
        want={'P0','Pplus','Pminus'} if st=='W5B' else {'P0','Pplus'}
        need(len(g)==len(want) and set(g.port_id)==want and p in want,'unbalanced matched block')
        need(len({rr[i]['canonical_sha256'] for i in g.id})==1,'workload drift')
        gg=g.set_index('port_id'); al=gg.loc[p]; un=gg.loc['P0']; best=g.loss_pp.min()
        row={**k,'aligned_port':p,'ports_tested':len(want),'aligned_loss_pp':al.loss_pp,'uniform_loss_pp':un.loss_pp,'best_tested_loss_pp':best,'uniform_minus_aligned_pp':un.loss_pp-al.loss_pp,'aligned_regret_pp':al.loss_pp-best}
        for m in METRICS[1:]: row['uniform_minus_aligned_'+m]=un[m]-al[m]
        blocks.append(row)
    b=pd.DataFrame(blocks); need(len(b)==3048,'block count')
    def summarize(g):
        v=g.uniform_minus_aligned_pp; eps=1e-9; r=g.aligned_regret_pp
        return {'blocks':len(g),'seeds':g.seed.nunique(),'aligned_mean_loss_pp':g.aligned_loss_pp.mean(),'uniform_mean_loss_pp':g.uniform_loss_pp.mean(),'mean_uniform_minus_aligned_pp':v.mean(),'wins':int((v>eps).sum()),'ties':int((abs(v)<=eps).sum()),'losses':int((v< -eps).sum()),'aligned_best_or_tied':int((r<=eps).sum()),'mean_aligned_regret_pp':r.mean(),'max_aligned_regret_pp':r.max(), 'mean_uniform_minus_aligned_queue_vehicle_min':g.uniform_minus_aligned_queue_s.mean()/60}
    summaries=[]
    for groupcols in [['stage','network','fleet_id','policy','soc'],['stage','network','fleet_id','policy','soc','requests'],['stage','network','fleet_id','policy','soc','requests','scenario','algorithm']]:
        for key,g in b.groupby(groupcols,sort=True): summaries.append({'aggregation':'|'.join(groupcols),**dict(zip(groupcols,key)),**summarize(g)})
    # Feasible allocations and tested set; integer rule exactly proportional in studied cells.
    feasible=[list(x) for x in itertools.product(range(1,5),repeat=3) if sum(x)==6]
    tested=[[2,2,2],[1,2,3],[3,2,1]]
    b.to_csv(out/'W6_04_MATCHED_ALLOCATION_BLOCKS.csv',index=False)
    pd.DataFrame(summaries).to_csv(out/'W6_04_ALLOCATION_SUMMARIES.csv',index=False)
    report={'status':'RETROSPECTIVE_DESCRIPTIVE_GUIDANCE_ONLY','source_sha256':{p.name:sha(p) for p in [epath,mpath,acceptance]},'runs':len(d),'blocks':len(b),'rule':'p_j=f_j/2 for tested F=12, P=6 allocations; for general positive integer allocations minimise sum of squared deviations from P*f_j/F, tie-break lexicographically in a fixed depot order; extension not validated','feasible_port_vectors':feasible,'W5B_tested_vectors':tested,'untested_vectors':[x for x in feasible if x not in tested], 'group_summaries':summaries,'limitations':['Post-outcome rule assessment; W5CD and W5E distinct seeds but previously inspected. No independent prospective validation.','Best tested allocation is a retrospective comparator, not a deployable oracle.','No new significance tests; block counts are not independent seed counts.','Only service loss guides rule; queue and other objectives can conflict.','No simulation executed. No source results modified.']}
    (out/'W6_04_ALLOCATION_GUIDANCE.json').write_text(json.dumps(report,indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x))+'\n')
    print(pd.DataFrame(summaries).query("aggregation == 'stage|network|fleet_id|policy|soc'").to_string(index=False))
if __name__=='__main__': main()
