"""Prediction from validated, normalized calibration records; no runtime import."""
import numpy as np
from w9_design import calibration,grids,NETS,MODELS,need

def predict(records,nboot=10000):
    expected={r['job_id']:r for r in calibration()};seen={};by={};workloads={}
    for r in records:
      jid=r['job_id'];need(jid in expected and jid not in seen,'Calibration ID mismatch');j=expected[jid]
      for k in ('network','model','seed','scenario','fleet_id','allocation','soc_milli','workload_group','roles','fleet','ports','policy','algorithm','routing','requests','total_ports','seed_index'):need(r[k]==j[k],'Calibration identity mismatch '+k)
      h=r['canonical_sha256'];need(isinstance(h,str) and len(h)==64 and all(c in '0123456789abcdef' for c in h),'Invalid workload hash')
      need(workloads.setdefault(j['workload_group'],h)==h,'Workload mismatch')
      need(type(r['unserved']) is int and 0<=r['unserved']<=150,'Invalid endpoint')
      need(r['energy_blocked_insertions']==r['energy_blocked_pairs']==r['prediction_unavailable_insertions']==r['baseline_unavailable_pairs']==0,'Energy or prediction unavailability: stop calibration')
      vs=r['vehicles'];need(len(vs)==12 and len({v['vehicle_id'] for v in vs})==12,'Vehicle coverage')
      total=0.;pressure=[];selected=[]
      for v in vs:
        for k in ('incomplete_station_coverage','no_route_candidates','none_with_route','energy_infeasible_candidates','charging_dependent_candidates','selected_requirement_mismatch','shutdown_events'):
            need(v[k]==0,'Calibration fails: '+k)
        need(v['calls']>=1,'Missing plan observer coverage')
        need(v['min_actual_slack_Wh']>=-1e-6 and v['min_no_charge_slack_Wh']>=-1e-6,'Insufficient plan headroom')
        w=float(v['withdrawn_Wh']);q=float(v['max_initial_need_Wh']);need(np.isfinite([w,q]).all() and w>=0 and q>=0,'Invalid energy')
        need(max(w,q)<=3600+1e-6,'Calibration depends on replenishment at 60% SOC')
        need(float(v['minimum_SOC_Wh'])>1800,'Reserve reached');total+=w;pressure.append(max(w,q));selected.append(max(w,float(v['max_selected_initial_need_Wh'])))
      seen[jid]=r
      by.setdefault((j['network'],j['model'],j['seed']),[]).append((total,pressure,r,selected))
    need(set(seen)==set(expected),'Incomplete calibration; no exclusions')
    for g in by.values():
      pairs={}
      for _,_,r,_ in g:pairs.setdefault((r['scenario'],r['fleet_id']),{})[r['allocation']]=r['unserved']
      need(len(pairs)==6 and all(x['aligned']==x['opposed'] for x in pairs.values()),'Within-fleet invariance failure')
    result={};rng=np.random.default_rng(20261213)
    for n in NETS:
      result[n]={'bands':{},'details':{}}
      for m in MODELS:
        blocks=[by[n,m,s] for s in sorted({s for nn,mm,s in by if (nn,mm)==(n,m)})];need(len(blocks)==8,'Wrong seed count')
        def calc(ix):
          z=[x for i in ix for x in blocks[i]];return [.2+np.mean([x[0] for x in z])/108000,.2+np.quantile([q for x in z for q in x[1]],.99)/9000,.2+np.quantile([q for x in z for q in x[3]],.99)/9000]
        point=calc(range(8));boots=np.asarray([calc(ix) for ix in rng.integers(0,8,(nboot,8))]);l=float(np.quantile(boots[:,0],.025));u=float(np.quantile(boots[:,1],.975))
        result[n]['bands'][m]=[l,u];result[n]['details'][m]={'point':point[:2],'bootstrap_sd':boots.std(0,ddof=1).tolist()[:2],'selected_station_band_descriptive':[l,float(np.quantile(boots[:,2],.975))]}
      result[n].update(grids(result[n]['bands']))
    return result
