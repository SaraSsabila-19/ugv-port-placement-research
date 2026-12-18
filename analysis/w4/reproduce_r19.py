"""Read-only endpoint reconciliation and R19 tables. No simulator imports."""
import csv, json, hashlib, statistics as st, math, re
from pathlib import Path
from collections import defaultdict
from scipy.stats import t
ROOT=Path(__file__).resolve().parent; E=ROOT/'evidence'; O=ROOT/'results'
def require(ok, msg):
    if not ok: raise ValueError(msg)
def read(n): return json.loads((E/n).read_bytes())
def sha(n): return hashlib.sha256((E/n).read_bytes()).hexdigest()
def eq(x,y): return math.isclose(x,y,rel_tol=0,abs_tol=1e-10)
def table(n,rows):
    with (O/n).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def ci(v,level):
    m=st.mean(v);sd=st.stdev(v);half=t.ppf((1+level)/2,len(v)-1)*sd/math.sqrt(len(v))
    return dict(estimate=m,sd=sd,lower=m-half,upper=m+half,n=len(v),confidence_level=level)
def contrasts(m):
    e=m['A_balanced']-m['A'];u=m['A_balanced_unequal_fleet']-m['A_proportional'];return dict(equal_fleet=e,unequal_fleet=u,interaction=u-e)
def main():
    O.mkdir(exist_ok=True)
    a=read('audit.json'); f=read('analysis_frozen.json'); c=read('completion_frozen.json'); r=read('CONFIRM_RELEASE.json'); w=read('W2_final_analysis.json'); old=read('offline_audit.json'); h=read('historical_seed_registry.json')
    for n,key in [('w4_job_endpoints.csv','endpoint_csv_sha256'),('analysis_frozen.json','analysis_sha256'),('completion_frozen.json','completion_sha256'),('CONFIRM_RELEASE.json','release_sha256')]:require(sha(n)==a[key],n+' fingerprint')
    require(sha('audit.json')=='d405920ce409977730abf6e7c8550254775502ab509df0c06057dc63b91710ea','live audit fingerprint');require(sha('W2_final_analysis.json')==old['w2_analysis_sha256'],'W2 source');require(sha('historical_seed_registry.json')==r['protocol']['historical_seed_registry_sha256'],'registry fingerprint');require(f['completion_report_sha256']==sha('completion_frozen.json') and f['release_sha256']==sha('CONFIRM_RELEASE.json'),'analysis linkage')
    require(a['status']=='W4_RAW_ENDPOINTS_RECONCILED' and a['new_simulations']==0 and not a['pilot_included'] and not f['pilot_included'] and c['pilot_excluded_from_inference'],'scope');require(c['status']=='W4_CONFIRMATORY_COMPLETED','completion status')
    fresh=set(); replay=set(); registry=[]
    for k,v in h.items():
        q=v['replay_seeds'];q=[x for l in q.values() for x in l] if isinstance(q,dict) else q
        fresh.update(v['trial_seeds']);replay.update(q);registry.append(dict(campaign=k,fresh_seed_count=len(set(v['trial_seeds'])),replay_reference_seed_count=len(set(q))))
    union=fresh|replay;pools={k:set(v) for k,v in r['protocol']['seed_pools'].items()}
    require(len(fresh)==448 and len(union)==640 and len(replay-fresh)==192,'seed inventory');require(all(not v&union for v in pools.values()),'historical overlap');require(not pools['confirmatory']&pools['pilot'] and not pools['confirmatory']&pools['technical'] and not pools['pilot']&pools['technical'],'phase overlap')
    with (E/'w4_job_endpoints.csv').open(newline='') as fp: rows=list(csv.DictReader(fp))
    require(len(rows)==len(r['jobs'])==len(c['receipt_sha256'])==3072,'job coverage');require(len(set(c['receipt_sha256'].values()))==3072,'duplicate receipt')
    cells=list(f['absolute_cell_means']); condition=defaultdict(list); block=defaultdict(dict); workload=defaultdict(list); counts=defaultdict(list); total=0
    for x,j in zip(rows,r['jobs']):
        require(x['job_id']==j['id'] and all(x[k]==str(j[k]) for k in ['seed_index','seed','scenario','cell','algorithm']),'job identity');require(x['receipt_sha256']==c['receipt_sha256'][j['id']],'receipt registry');require(bool(re.fullmatch('[0-9a-f]{64}',x['canonical_sha256'])),'canonical format')
        i=int(x['seed_index']);u=int(x['unserved_requests']);n=int(x['completed_requests']);require(0<=u<=150 and n+u==150,'request count');require(j['phase']=='confirmatory' and j['requests']==150 and j['seed'] in pools['confirmatory'],'job scope');total+=u
        key=(x['scenario'],x['algorithm'],x['cell']);require(key not in block[i],'duplicate seed cell');block[i][key]=u*100/150;condition[key].append(u*100/150);workload[i,x['scenario']].append(x['canonical_sha256']);counts[x['cell']].append(u)
    require(total==a['unserved_requests']==228640 and 150*len(rows)-total==a['completed_requests']==232160,'aggregate totals');require(set(block)==set(range(128)) and all(len(v)==24 for v in block.values()),'seed coverage');require(len(workload)==384 and all(len(v)==8 and len(set(v))==1 for v in workload.values()) and len({v[0] for v in workload.values()})==384,'matched workloads')
    um={};w2={}; wm=defaultdict(dict)
    for x in w['seed_means']:
        require(x['cell'] not in wm[x['index']],'W2 duplicate cell');wm[x['index']][x['cell']]=x['unserved_per_100']
    require(set(wm)==set(range(128)) and all(set(v)==set(cells) for v in wm.values()),'W2 seed coverage')
    for i in range(128):
        m={k:st.mean(v for (s,al,cell),v in block[i].items() if cell==k) for k in cells};um[i]=contrasts(m);w2[i]=contrasts(wm[i]); ref=f['seed_contrasts'][i];require(ref['seed_index']==i and ref['seed']==r['protocol']['seed_pools']['confirmatory'][i] and all(eq(um[i][k],ref[k]) for k in um[i]),'seed contrasts')
    stats=[];abs_rows=[];seed_rows=[];strata=[]
    for net,cs in [('UTP',w2),('UM',um)]:
        for k in ('equal_fleet','unequal_fleet','interaction'):
            v=[cs[i][k] for i in range(128)];level=.95 if k=='interaction' else (.9875 if net=='UTP' else .975);res=ci(v,level)
            ref=(w['intervals']['primary']['interaction'] if k=='interaction' else w['intervals']['service_secondary']['port_at_'+k]) if net=='UTP' else f['primary_interaction' if k=='interaction' else 'secondary_'+k+'_balancing']
            require(all(eq(res[q],ref['mean' if q=='estimate' and net=='UTP' else q]) for q in ['estimate','sd','lower','upper']),'CI reconciliation '+net+k)
            stats.append(dict(network=net,contrast=k,**res,positive=sum(x>1e-10 for x in v),negative=sum(x< -1e-10 for x in v),zero=sum(abs(x)<=1e-10 for x in v)))
        for i in range(128):seed_rows.append(dict(network=net,seed_index=i,seed=h['W2']['trial_seeds'][i] if net=='UTP' else r['protocol']['seed_pools']['confirmatory'][i],**cs[i]))
        for k in cells:
            mean=st.mean(wm[i][k] for i in wm) if net=='UTP' else sum(counts[k])*100/(150*len(counts[k]));ref=old['w2_cell_means' if net=='UTP' else 'um_cell_means'][k];require(eq(mean,ref),'cell mean');n=768*150;u=round(mean*n/100);require(eq(mean,u*100/n),'count lattice');abs_rows.append(dict(network=net,cell=k,mean_unserved_per_100=mean,unserved_requests=u,request_instances=n))
    for (s,al,k),v in sorted(condition.items()):require(len(v)==128 and eq(st.mean(v),f['scenario_cell_algorithm_means']['|'.join((s,k,al))]),'condition means')
    wcond={(x['scenario'],x['algorithm'],x['cell']):x['unserved_per_100'] for x in w['absolute_means'] if x['scenario']!='equal_average'};require(set(wcond)==set(condition),'W2 condition coverage')
    for net in ['UTP','UM']:
        means=wcond if net=='UTP' else {k:st.mean(v) for k,v in condition.items()}
        for s in ['nominal','academic','hostel']:
            for al in ['greedy','hungarian']:
                m={k:means[s,al,k] for k in cells};strata.append(dict(network=net,scenario=s,algorithm=al,**m,**contrasts(m)))
    table('cross_network_contrasts.csv',stats);table('absolute_cell_means.csv',abs_rows);table('seed_contrasts.csv',seed_rows);table('descriptive_strata.csv',strata);table('historical_seed_inventory.csv',registry)
    report=dict(status='R19_ENDPOINT_TABLES_REPRODUCED',jobs=3072,request_rows=460800,receipt_registry_matches=3072,workloads=384,um_seed_contrasts=128,w2_seed_contrasts=128,intervals_reproduced=6,historical_fresh_seeds=len(fresh),historical_additional_replay_reference_seeds=len(replay-fresh),historical_union=len(union),historical_overlap=0,pilot_overlap=0,pilot_included=False,raw_payloads_rehashed_here=0,live_raw_payload_hashes_reported=a['raw_payload_hashes_verified'],new_simulations=0,source_sha256={p.name:sha(p.name) for p in sorted(E.iterdir())},um_unserved=total,utp_unserved=sum(x['unserved_requests'] for x in abs_rows if x['network']=='UTP'))
    (O/'verification.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
