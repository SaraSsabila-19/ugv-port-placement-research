"""Draft endpoint inference on fully matched, externally authenticated records."""
import numpy as np
from scipy.stats import t,beta
from w9_design import need,NETS,MODELS,SCENARIOS,FLEETS,PORTS,charger,threshold

SD_FLOOR_PP=100/450  # one request per 150 across three equally weighted scenario blocks

def bounds(x,alpha):
    x=np.asarray(x,dtype=float);need(x.ndim==1 and len(x)>=2 and np.isfinite(x).all(),'Invalid sample')
    mean=float(x.mean());sd=float(x.std(ddof=1));effective=max(sd,SD_FLOOR_PP);h=float(t.ppf(1-alpha,len(x)-1)*effective/np.sqrt(len(x)))
    k=int(np.count_nonzero(np.abs(x-x[0])>1e-12));n=len(x);nonzero=int(np.count_nonzero(np.abs(x)>1e-12))
    return {'mean':mean,'sd':sd,'effective_sd':effective,'lower':mean-h,'upper':mean+h,'n':n,'degenerate':sd<=1e-12,'variance_floor_applied':sd<SD_FLOOR_PP,'constant_observed':bool(k==0),'different_from_first_count':k,'constant_value':float(x[0]) if k==0 else None,'zero_count':n-nonzero,'nonzero_event_upper95':1.0 if nonzero==n else float(beta.ppf(.95,nonzero+1,n-nonzero)),'nonzero_event_lower95':0.0 if nonzero==0 else float(beta.ppf(.05,nonzero,n-nonzero+1))}
def positive_p(x):
    b=bounds(x,.05)
    return float(t.sf(b['mean']/(b['effective_sd']/np.sqrt(b['n'])),b['n']-1))
def holm(ps,alpha=.05):
    out={k:False for k in ps};ordered=sorted(ps,key=lambda k:(ps[k],k))
    for i,k in enumerate(ordered):
      if ps[k]>alpha/(len(ps)-i):break
      out[k]=True
    return out

def validate(records,registry):
    expected={j['job_id']:j for j in registry};seen={};groups={}
    for r in records:
      k=r['job_id'];need(k in expected and k not in seen,'Duplicate or unregistered job');j=expected[k]
      for field in ('network','model','seed','seed_index','scenario','fleet_id','allocation','total_ports','soc_milli','workload_group','algorithm','routing','requests','roles','fleet','ports','policy'):
        need(r[field]==j[field],'Registry mismatch: '+field)
      need(type(r['unserved']) is int and 0<=r['unserved']<=150,'Endpoint invalid')
      h=r['canonical_sha256'];need(isinstance(h,str) and len(h)==64 and all(c in '0123456789abcdef' for c in h),'Malformed workload hash')
      need(groups.setdefault(r['workload_group'],h)==h,'Workload mismatch')
      seen[k]=r
    need(set(seen)==set(expected),'Incomplete campaign: stop, no complete-case deletion')
    return list(seen.values())

def analyze_a(records,pred):
    rows=validate(records,threshold(pred)); x={}
    for r in rows:x[(r['network'],r['model'],r['soc_milli'],r['seed_index'],r['scenario'],r['fleet_id'],r['allocation'])]=r['unserved']
    vals={};points={};h2={};h3={}
    for n in NETS:
      points[n]={}
      for m in MODELS:
        pp=pred[n]['points'][m];points[n][m]={}
        for s in sorted(set(pp.values())):
          a=np.array([[[x[n,m,s,i,sc,f,'opposed']-x[n,m,s,i,sc,f,'aligned'] for f in FLEETS] for sc in SCENARIOS] for i in range(16)])
          d=a.mean(1)*100/150; A=d.mean(1);vals[n,m,s]=A
          event=(a!=0).any(axis=(1,2));k=int(event.sum());nb=len(event)
          # one-sided 95% event-rate bound, descriptive; TOST family across four g4 points
          up=1. if k==nb else float(beta.ppf(.95,k+1,nb-k))
          eq=[bounds(d[:,i],.0125) for i in range(2)]
          equivalent=all(b['lower']>-.5 and b['upper']<.5 for b in eq)
          status='exact_observed' if k==0 else 'approximately_invariant' if equivalent else 'invariance_not_supported'
          points[n][m][str(s)]={'A':bounds(A,.025),'orientations':[bounds(d[:,i],.025) for i in range(2)],'seed_event_count':k,'event_upper95':up,'classification':status,'A_positive_descriptive':bool(positive_p(A)<.05)}
        h2[f'{n}|{m}']=positive_p(vals[n,m,pp['g1']])
      sd=pred[n]['sD'];h3[n]=positive_p(vals[n,'ESOGU',sd]-vals[n,'E0',sd])
    location={}
    for n in NETS:
      for m in MODELS:
        p=points[n][m];positive=[int(k) for k,v in p.items() if v['A_positive_descriptive']];invariant=[int(k) for k,v in p.items() if v['classification'] in ('exact_observed','approximately_invariant')]
        location[f'{n}|{m}']={'largest_positive_milli':max(positive,default=None),'smallest_invariant_milli':min(invariant,default=None),'overlapping_order':bool(positive and invariant and max(positive)>=min(invariant)),'grid_labels_by_soc':{str(s):[k for k,v in pred[n]['points'][m].items() if v==s] for s in sorted(set(pred[n]['points'][m].values()))}}
    return {'points':points,'H_A4_location':location,'H_A2_p':h2,'H_A2_Holm':holm(h2),'H_A3_p':h3,'H_A3_Holm':holm(h3),'H_A3_paired_intervals':{n:bounds(vals[n,'ESOGU',pred[n]['sD']]-vals[n,'E0',pred[n]['sD']],.025) for n in NETS},'H_A1_scope':'g4 point; exact sample event counts, TOST Bonferroni four points, IUT within point; sD assessment secondary','H_A4_scope':'Descriptive grid classifications only; no universal threshold'}

def classify_c(d,margin=.5):
    """d shape seeds x 7 ordered capacities x 2 orientations."""
    need(np.shape(d)==(32,7,2),'C sample shape');a=.0125;bad_alpha=a/3
    rows={};cert=None;active=True
    for p in reversed(range(6,13)):
      ar=d[:,p-6,:];v=[ar.mean(1),ar[:,0],ar[:,1]];m=[margin,1.,1.]
      u=[bounds(z,a) for z in v];bad=[bounds(z,bad_alpha) for z in v]
      pass_local=all(x['upper'] is not None and x['upper']<margin for x,margin in zip(u,m))
      fail_local=any(x['lower'] is not None and x['lower']>margin for x,margin in zip(bad,m))
      if active and pass_local:cert=p
      else:active=False
      zero_events=[int(np.count_nonzero(np.abs(z)>1e-12)) for z in v]
      event_upper=[1.0 if k==len(ar) else float(beta.ppf(.95,k+1,len(ar)-k)) for k in zero_events]
      rows[str(p)]={'nonzero_seed_counts':zero_events,'nonzero_event_upper95':event_upper,'pointwise_95':[bounds(z,.025) for z in v],'upper_tests':u,'lower_tests':bad,'margin':m,'local_pass_descriptive':pass_local,'insufficient_at_12':p==12 and fail_local}
    status='certified' if cert is not None else 'insufficient_at_12_only' if rows['12']['insufficient_at_12'] else 'unresolved'
    return {'certified_capacity':cert,'extra_ports':None if cert is None else cert-6,'classification':status,'curves':rows}

def analyze_c(records):
    rows=validate(records,charger()); x={}
    for r in rows:x[r['network'],r['seed_index'],r['scenario'],r['fleet_id'],r['allocation'],r['total_ports']]=r['unserved']
    ans={}
    for n in NETS:
      d=np.array([[[np.mean([x[n,i,sc,f,'opposed',p]-x[n,i,sc,f,'aligned',6] for sc in SCENARIOS])*100/150 for f in FLEETS] for p in PORTS] for i in range(32)])
      ans[n]=classify_c(d);ans[n]['descriptive_margin_sensitivity']={str(m):{'certified_capacity':classify_c(d,m)['certified_capacity'],'classification':classify_c(d,m)['classification']} for m in (.25,.75)}
      ans[n]['descriptive_raw_crossings']=raw_crossings(d.mean((0,2)))
      ans[n]['descriptive_isotonic_crossing']=bootstrap_crossing(d)
    return ans

def raw_crossings(y):
    y=np.asarray(y);out=[]
    for i,v in enumerate(y):
      if v==0:out.append(float(i+6))
      if i and y[i-1]*v<0:out.append(float(i+5-y[i-1]/(v-y[i-1])))
    return out


def isotonic_decreasing(y):
    blocks=[]
    for v in y:
      blocks.append([float(v),1])
      while len(blocks)>1 and blocks[-2][0]/blocks[-2][1]<blocks[-1][0]/blocks[-1][1]:
        b=blocks.pop();a=blocks.pop();blocks.append([a[0]+b[0],a[1]+b[1]])
    return np.array([total/n for total,n in blocks for _ in range(n)])
def crossing(y):
    z=isotonic_decreasing(y)
    if z[0]<=0:return 6.,'left_censored'
    if z[-1]>0:return 13.,'right_censored' # sortable sentinel only, never reported as capacity
    k=next(i for i,v in enumerate(z) if v<=0)
    return float(5+k+z[k-1]/(z[k-1]-z[k])),'interior'
def bootstrap_crossing(d,nboot=10000):
    av=d.mean(2);p,state=crossing(av.mean(0));rng=np.random.default_rng(20261213);res=[crossing(av[ix].mean(0)) for ix in rng.integers(0,len(av),(nboot,len(av)))];vals=np.array([v for v,_ in res]);left=sum(s=='left_censored' for _,s in res)/nboot;right=sum(s=='right_censored' for _,s in res)/nboot
    lo,hi=np.quantile(vals,[.025,.975]);
    return {'point':p if state=='interior' else None,'point_status':state,'lower':None if left>=.025 or lo<=6 else float(lo),'upper':None if right>=.025 or hi>12 else float(hi),'left_censored_fraction':left,'right_censored_fraction':right,'raw_curve':av.mean(0).tolist(),'isotonic_curve':isotonic_decreasing(av.mean(0)).tolist(),'note':'Descriptive crossing in total ports, not certification. Censored limits are not numerical estimates.'}
