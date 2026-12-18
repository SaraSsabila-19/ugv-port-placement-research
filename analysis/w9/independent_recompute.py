"""Independent endpoint contrast calculation; does not import frozen analysis."""
import csv,json,math,statistics,itertools
from pathlib import Path
from scipy.stats import t,beta
import numpy as np
R=Path(__file__).resolve().parent
A=json.loads((R/'A.json').read_text()); C=json.loads((R/'C.json').read_text()); pred=json.loads((R/'step06_metadata/PREDICTION.json').read_text())
records=list(csv.DictReader((R/'endpoints.csv').open())); a={};c={};N=0;max_error=0
for r in records:
 n,m,s,i,sc,f,al,p=(r['network'],r['model'],int(r['soc_milli']),int(r['seed_index']),r['scenario'],r['fleet_id'],r['allocation'],int(r['total_ports']))
 target,key=(a,(n,m,s,i,sc,f,al)) if r['stage']=='CONF-A' else (c,(n,i,sc,f,al,p))
 assert key not in target;target[key]=int(r['unserved'])
assert len(a)==3648 and len(c)==3072
scs=('nominal','academic','hostel');fs=('Fplus','Fminus');nets=('UTP','UM');mods=('E0','ESOGU')
def cmp(x,y):
 global N,max_error
 if isinstance(x,(float,int)) and not isinstance(x,bool):
  e=abs(x-y);assert e<1e-9,(x,y,e);max_error=max(e,max_error)
 else: assert x==y,(x,y)
 N+=1
def stats(v,alpha):
 mean=statistics.mean(v);sd=statistics.stdev(v);eff=max(sd,2/9);hw=t.isf(alpha,len(v)-1)*eff/math.sqrt(len(v));return mean,sd,eff,mean-hw,mean+hw
def verify(v,b,alpha):
 for k,x in zip(('mean','sd','effective_sd','lower','upper'),stats(v,alpha)):cmp(x,b[k])
def pval(v):
 m,sd,e,_,_=stats(v,.05);return float(t.sf(m*math.sqrt(len(v))/e,len(v)-1))
def holm(p):
 running=0;out={}
 for j,(k,v) in enumerate(sorted(p.items(),key=lambda kv:kv[1])):
  running=max(running,min(1,v*(len(p)-j)));out[k]=running
 return out
vmap={};p2={};p3={};ind_a=[]
for n,m in itertools.product(nets,mods):
 pp=pred[n]['points'][m]; positives=[]; invariant=[]
 for s in sorted(set(pp.values())):
  ints=[[[a[n,m,s,i,sc,f,'opposed']-a[n,m,s,i,sc,f,'aligned'] for sc in scs] for f in fs] for i in range(16)]
  orient=[[sum(v[k])*2/9 for v in ints] for k in range(2)];v=[(x+y)/2 for x,y in zip(*orient)];vmap[n,m,s]=v
  rec=A['points'][n][m][str(s)];verify(v,rec['A'],.025)
  for x,b in zip(orient,rec['orientations']):verify(x,b,.025)
  event=sum(any(z for f in i for z in f) for i in ints);cmp(event,rec['seed_event_count']);cmp(1 if event==16 else beta.ppf(.95,event+1,16-event),rec['event_upper95'])
  eq=all(stats(x,.0125)[3]>-.5 and stats(x,.0125)[4]<.5 for x in orient); cls='exact_observed' if event==0 else 'approximately_invariant' if eq else 'invariance_not_supported';cmp(cls,rec['classification']);pos=pval(v)<.05;cmp(pos,rec['A_positive_descriptive'])
  if pos:positives.append(s)
  if cls!='invariance_not_supported':invariant.append(s)
  ind_a.append({'network':n,'model':m,'soc_milli':s,'mean_pp':statistics.mean(v),'class':cls,'seed_events':event})
 p2[n+'|'+m]=pval(vmap[n,m,pp['g1']]);cmp(p2[n+'|'+m],A['H_A2_p'][n+'|'+m]);loc=A['H_A4_location'][n+'|'+m];cmp(max(positives,default=None),loc['largest_positive_milli']);cmp(min(invariant,default=None),loc['smallest_invariant_milli']);cmp(bool(positives and invariant and max(positives)>=min(invariant)),loc['overlapping_order'])
for n in nets:
 s=pred[n]['sD'];d=[x-y for x,y in zip(vmap[n,'ESOGU',s],vmap[n,'E0',s])];p3[n]=pval(d);cmp(p3[n],A['H_A3_p'][n]);verify(d,A['H_A3_paired_intervals'][n],.025)
for ps,key in [(p2,'H_A2_Holm'),(p3,'H_A3_Holm')]:
 for k,p in holm(ps).items():cmp(p<=.05,A[key][k])
# Independently compute descending fixed sequence, orientation guards, and sensitivity.
bootstrap_checks={}
ind_c={}
for n in nets:
 data={}
 for p in range(6,13):
  orient=[[sum(c[n,i,sc,f,'opposed',p]-c[n,i,sc,f,'aligned',6] for sc in scs)*2/9 for i in range(32)] for f in fs];data[p]=[[(x+y)/2 for x,y in zip(*orient)],*orient]
  row=C[n]['curves'][str(p)]
  for i,x in enumerate(data[p]):
   for field,alpha in [('pointwise_95',.025),('upper_tests',.0125),('lower_tests',.0125/3)]:verify(x,row[field][i],alpha)
   k=sum(abs(v)>1e-12 for v in x);cmp(k,row['nonzero_seed_counts'][i]);cmp(1 if k==32 else beta.ppf(.95,k+1,32-k),row['nonzero_event_upper95'][i])
 for margin in (.5,.25,.75):
  cert=None
  for p in range(12,5,-1):
   if all(stats(x,.0125)[4]<lim for x,lim in zip(data[p],(margin,1,1))):cert=p
   else:break
  fail=any(stats(x,.0125/3)[3]>lim for x,lim in zip(data[12],(margin,1,1)));cls='certified' if cert is not None else 'insufficient_at_12_only' if fail else 'unresolved'
  tgt=C[n] if margin==.5 else C[n]['descriptive_margin_sensitivity'][str(margin)];cmp(cert,tgt['certified_capacity']);cmp(cls,tgt['classification'])
  if margin==.5:ind_c[n]={'certified_capacity':cert,'classification':cls}
 # Independent isotonic fit by min-max of contiguous interval means, then seeded bootstrap.
 av=np.array([data[p][0] for p in range(6,13)]).T
 # for increasing min-max reversed; decreasing formula min_start max_end on original values
 def iso_batch(Y):
  means={(l,r):Y[:,l:r+1].mean(axis=1) for l in range(7) for r in range(l,7)}
  return np.column_stack([np.min(np.stack([np.max(np.stack([means[l,r] for r in range(i,7)]),axis=0) for l in range(i+1)]),axis=0) for i in range(7)])
 Y=av[np.random.default_rng(20261213).integers(0,32,(10000,32))].mean(axis=1);Z=iso_batch(Y);z=iso_batch(av.mean(0)[None,:])[0];b=C[n]['descriptive_isotonic_crossing']
 for x,y in zip(z,b['isotonic_curve']):cmp(float(x),y)
 left=Z[:,0]<=0;right=Z[:,-1]>0; bootstrap_checks[n]={"independent_left_fraction":float(left.mean()),"independent_right_fraction":float(right.mean()),"frozen_left_fraction":b["left_censored_fraction"],"frozen_right_fraction":b["right_censored_fraction"],"near_zero_terminal_fits":int((np.abs(Z[:,-1])<=1e-12).sum())}; assert abs(left.mean()-b["left_censored_fraction"])<=.001 and abs(right.mean()-b["right_censored_fraction"])<=.001
 vals=[]
 for q in Z:
  if q[0]<=0:vals.append(6.)
  elif q[-1]>0:vals.append(13.)
  else:
   k=next(i for i,x in enumerate(q) if x<=0);vals.append(5+k+q[k-1]/(q[k-1]-q[k]))
 lo,hi=np.quantile(vals,[.025,.975]); lower=None if left.mean()>=.025 or lo<=6 else float(lo); upper=None if right.mean()>=.025 or hi>12 else float(hi)
 bootstrap_checks[n].update(independent_lower=lower,independent_upper=upper,frozen_lower=b['lower'],frozen_upper=b['upper'])
 assert (lower is None)==(b['lower'] is None) and (upper is None)==(b['upper'] is None)
 # Separate exact-count sensitivity at zeros, not a replacement of frozen inference.
 count_av=np.rint(av*9).astype(np.int64); assert np.max(np.abs(av-count_av/9))<1e-12
 Y_count=count_av[np.random.default_rng(20261213).integers(0,32,(10000,32))].sum(axis=1); Z_count=iso_batch(Y_count); left0=Z_count[:,0]<=0; right0=Z_count[:,-1]>0
 vals0=[]
 for q in Z_count:
  if q[0]<=0:vals0.append(6.)
  elif q[-1]>0:vals0.append(13.)
  else:
   k=next(i for i,x in enumerate(q) if x<=0);vals0.append(5+k+q[k-1]/(q[k-1]-q[k]))
 lo0,hi0=np.quantile(vals0,[.025,.975]);bootstrap_checks[n].update(integer_count_left_fraction=float(left0.mean()),integer_count_right_fraction=float(right0.mean()),integer_count_lower=None if left0.mean()>=.025 or lo0<=6 else float(lo0),integer_count_upper=None if right0.mean()>=.025 or hi0>12 else float(hi0),exact_zero_terminal_fits=int((Z_count[:,-1]==0).sum()))
report={'status':'PRIMARY_AND_POINTWISE_RECOMPUTATION_PASS_BOOTSTRAP_ROUNDING_REPORTED','comparisons':N,'max_absolute_numeric_difference':max_error,'CONF_A_jobs':len(a),'CONF_C_jobs':len(c),'H_A2_Holm_adjusted_p':holm(p2),'H_A3_Holm_adjusted_p':holm(p3),'E9_C':ind_c,'bootstrap_checks':bootstrap_checks,'new_simulations':0}
(R/'independent_recompute.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
