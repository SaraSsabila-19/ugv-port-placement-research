"""Read-only export reconciliation; requires original C2 ZIP and pandas.
Usage: python reproduce.py /path/to/C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip
Writes only the derived results in this review package. No simulation.
"""
import hashlib, json, io, zipfile, sys
from pathlib import Path
import pandas as pd
import numpy as np

def need(ok, msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def main(c2):
    root=Path(__file__).resolve().parent
    a=root/'evidence/UTP'; b=root/'evidence/UM'; out=root/'results'
    r=json.loads((a/'utp_export_report.json').read_text())
    ur=json.loads((b/'regime_report.json').read_text())
    need(sha((a/'utp_export_report.json').read_bytes())=='2bce8a81cda83d401139a06aed18b1bb0b2460b61e9a56fe77ff3db35d6a3a7d','UTP report')
    need(sha((b/'regime_report.json').read_bytes())=='5d0906f0c8ab8ce331c5264c204a02bc443399be67e909c22956623fdea95dec','UM report')
    for folder,rep in [(a,r),(b,ur)]:
        for name,digest in rep['output_hashes'].items():
            need(sha((folder/name).read_bytes())==digest,'Evidence hash '+name)
    j=pd.read_csv(a/'utp_job_cohorts.csv',dtype={'run_id':str})
    d=pd.read_csv(a/'utp_job_depot_access.csv')
    s=pd.read_csv(a/'utp_static_access.csv')
    u=pd.read_csv(b/'job_regime.csv')
    need(len(j)==3072 and j.job_number.is_unique and j.run_id.is_unique,'UTP job inventory')
    need(len(d)==9216 and not d.duplicated(['job_number','role']).any(),'UTP role inventory')
    need(len(s)==219 and not s.duplicated(['role','pickup_node']).any(),'UTP static inventory')
    need(sha(Path(c2).read_bytes())=='dca689ca8f5c5c95be6455f06519adc8563b944d68fd2e4ca684f71dbdab2223','Original C2 archive hash')
    prefix='C2_reproducibility_v1/campaigns/W2/'
    with zipfile.ZipFile(c2) as z:
        pb=z.read(prefix+'protocol.json')
        need(sha(pb)=='df591ebef07718f3b28ebe98dbea5b08d8dc6fd225dea18ca7e6d1582c8eb507','W2 protocol')
        prot=json.loads(pb); comp=json.loads(z.read(prefix+'completion_receipt.json'))
        with zipfile.ZipFile(io.BytesIO(z.read(prefix+'receipts.zip'))) as rz:
            need(set(rz.namelist())-{'SHA256SUMS.txt'}==set(comp['receipt_hashes']),'Receipt archive inventory')
            jidx=j.set_index('job_number'); checked=0
            for i,job in enumerate(prot['jobs']):
                name=f'{i:04d}.json'; raw=rz.read(name)
                need(sha(raw)==comp['receipt_hashes'][name],'Receipt '+name)
                rr=json.loads(raw)
                need(rr['job']==job and rr['job_number']==i and rr['protocol_sha256']==sha(pb),'Receipt identity '+name)
                if job['phase']!='extension': continue
                x=jidx.loc[i]; rec=rr['record']
                need((str(x.run_id),x.seed_index,x.scenario,x.cell,x.algorithm)==(str(rec['run_id']),job['index'],job['scenario'],job['cell'],job['algorithm']),'Job identity '+name)
                need(x.completed==rec['completed_requests'] and x.unserved==rec['unserved_requests'] and abs(x.duration_s-rec['duration_s'])<1e-9,'Job endpoint '+name)
                checked+=1
        need(checked==3072,'Fresh jobs')
        weights={}
        for scenario in ('nominal','academic','hostel'):
            ht=pd.read_csv(io.BytesIO(z.read(prefix+scenario+'/hotspot_locations.csv')))
            weights[scenario]=ht.loc[ht.demand_weight.fillna(0)>0].groupby('node').demand_weight.sum()
            need(len(weights[scenario])==73 and abs(weights[scenario].sum()-173)<1e-9,'Frozen weights')
    m=d.merge(j[['job_number','scenario','unserved']],on=['job_number','scenario'],validate='many_to_one')
    need(len(m)==9216 and (m.pickup_within_480s==150).all() and (m.unserved_within_480s==m.unserved).all(),'UTP request coverage')
    need(set(s.role)==set(r['graph']['depot_nodes']) and (s.within_480s==(s.pickup_completion_s<=480)).all(),'Static flags')
    need((s.depot_node==s.role.map(r['graph']['depot_nodes'])).all(),'Static depot nodes')
    need((s.groupby('role').pickup_node.nunique()==73).all() and s.pickup_node.nunique()==73,'Static node set')
    coverage=[]
    for x in r['coverage']:
        role=x['role']; scenario=x['scenario']; w=weights[scenario]
        ss=s[s.role==role].set_index('pickup_node')
        need(set(w.index)==set(ss.index),'Static weight support')
        covered=ss.within_480s.astype(bool)
        group=m[(m.scenario==scenario)&(m.role==role)]
        rr=dict(network='UTP',scenario=scenario,role=role,covered_nodes=int(covered.sum()),positive_nodes=len(w),weight_pct=float(100*w[covered].sum()/w.sum()),actual_pct=float(100*group.pickup_within_480s.sum()/(150*len(group))),max_pickup_s=float(ss.pickup_completion_s.max()))
        need(rr['covered_nodes']==x['covered_nodes'] and abs(rr['max_pickup_s']-x['max_pickup_s'])<1e-9 and abs(rr['actual_pct']-100*x['actual_coverage_share'])<1e-9 and abs(rr['weight_pct']-100*x['reference_weight_share'])<1e-9,'Coverage summary')
        coverage.append(rr)
    um_cov=pd.read_csv(b/'depot_access.csv')
    us=pd.read_csv(b/'static_depot_access.csv')
    need(len(us)==537 and not us.duplicated(['role','pickup_node']).any() and (us.within_480s==(us.pickup_completion_s<=480)).all(),'UM static records')
    for x in um_cov.itertuples(index=False):
        ss=us[us.role==x.role]
        need(len(ss)==x.nodes_total and ss.within_480s.sum()==x.nodes_within and abs(ss.pickup_completion_s.max()-x.max_pickup_s)<1e-9,'UM static summary')
        coverage.append(dict(network='UM',scenario=x.scenario,role=x.role,covered_nodes=x.nodes_within,positive_nodes=x.nodes_total,weight_pct=x.hotspot_weight_pct,actual_pct=x.actual_pickup_instances_within_pct,max_pickup_s=x.max_pickup_s))
    cols=[f'arrival_{i}_{i+10}min_{k}' for i in (0,10,20) for k in ('requests','unserved')]
    seeds=pd.read_csv(root/'evidence/seed_contrasts.csv')
    cohorts=[]; ops=[]
    for net,t in [('UTP',j),('UM',u)]:
        need(len(t)==3072 and not t.duplicated(['seed_index','scenario','cell','algorithm']).any(),'Job inventory '+net)
        need((t.groupby(['seed_index','scenario']).size()==8).all() and t.seed_index.nunique()==128,'Blocks '+net)
        need((t.groupby(['seed_index','scenario'])[cols[::2]].nunique()==1).all().all(),'Cohort matching '+net)
        need((t[cols[::2]].sum(axis=1)==150).all() and (t[cols[1::2]].sum(axis=1)==t.unserved).all() and (t.completed+t.unserved==150).all(),'Request totals '+net)
        need((t[cols]>=0).all().all() and (t[cols[1::2]].to_numpy()<=t[cols[::2]].to_numpy()).all(),'Cohort counts '+net)
        for i in (0,10,20):
            n=int(t[f'arrival_{i}_{i+10}min_requests'].sum()); loss=int(t[f'arrival_{i}_{i+10}min_unserved'].sum())
            cohorts.append(dict(network=net,arrival_cohort=f'{i}-{i+10}min',requests=n,unserved=loss,unserved_pct=100*loss/n,unserved_per_episode=loss/len(t)))
        pivot=t.groupby(['seed_index','cell']).unserved.mean().unstack()*100/150
        eq=pivot.A_balanced-pivot.A; un=pivot.A_balanced_unequal_fleet-pivot.A_proportional
        ref=seeds[seeds.network==net].set_index('seed_index')
        need(np.allclose(np.column_stack([eq,un,un-eq]),ref.loc[pivot.index,['equal_fleet','unequal_fleet','interaction']],atol=1e-10,rtol=0),'Frozen seed contrasts '+net)
        ops.append(dict(network=net,jobs=len(t),requests=int((t.completed+t.unserved).sum()),completed=int(t.completed.sum()),unserved=int(t.unserved.sum()),unserved_pct=100*t.unserved.sum()/(150*len(t)),mean_completed_per_episode=t.completed.mean(),mean_completed_per_vehicle=t.completed.mean()/12,mean_duration_min=t.duration_s.mean()/60,pooled_completions_per_fleet_hour=t.completed.sum()*3600/t.duration_s.sum(),mean_episode_completions_per_fleet_hour=(t.completed*3600/t.duration_s).mean()))
    cc=pd.DataFrame(cohorts)
    for x in r['cohorts']:
        y=cc[(cc.network=='UTP')&(cc.arrival_cohort==x['arrival_cohort'])].iloc[0]
        need(y.requests==x['requests'] and y.unserved==x['unserved'] and abs(y.unserved_pct-100*x['unserved_rate'])<1e-10,'UTP cohort report')
    for i in (0,10,20):
        y=cc[(cc.network=='UM')&(cc.arrival_cohort==f'{i}-{i+10}min')].iloc[0]
        sc=ur['overall']['sum_counts']
        need(y.requests==sc[f'arrival_{i}_{i+10}min_requests'] and y.unserved==sc[f'arrival_{i}_{i+10}min_unserved'],'UM cohort report')
    out.mkdir(exist_ok=True)
    for name,frame in [('cross_network_arrival_cohorts.csv',cc),('cross_network_depot_coverage.csv',pd.DataFrame(coverage)),('cross_network_operating_metrics.csv',pd.DataFrame(ops))]:
        frame.to_csv(out/name,index=False)
    report=dict(status='R22D_EXPORT_RECONCILIATION_PASS',utp_uploaded_hashes=6,um_uploaded_hashes=5,archived_W2_receipts_rehashed=3084,utp_jobs_reconciled=checked,utp_job_role_records=len(m),utp_static_pairs=len(s),um_static_pairs=len(us),seed_contrast_rows_reconciled=256,utp_matched_seed_scenario_groups=384,um_matched_seed_scenario_groups=384,new_simulations=0,original_files_modified=0,scope='Export-level recomputation and W2 receipt-byte checks; raw CSVs and path travel times were checked on VM, not reread/recomputed here. UM coverage summary retained from R22A; UM weight and realized coverage not independently reconstructed in this script.',derived_hashes={name:sha((out/name).read_bytes()) for name in ['cross_network_arrival_cohorts.csv','cross_network_depot_coverage.csv','cross_network_operating_metrics.csv']})
    (out/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__': main(sys.argv[1])
