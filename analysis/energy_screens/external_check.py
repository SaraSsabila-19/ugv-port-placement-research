import numpy as np, pandas as pd, pathlib, sys, json
from scipy.stats import qmc
D=pathlib.Path(__file__).parent;O=D/'outputs';sys.path.insert(0,str(D));import w6_02_external_energy_assessment as w
# prior W6 traces were already analysed; use same retained intervals and fixed mass.
U=qmc.Sobol(5,scramble=True,seed=8402).random_base2(12); c=.006+.034*U[:,0];drag=.6+U[:,1];eta=.75+.2*U[:,2];aux=50+200*U[:,3];regen=.7*U[:,4];out=[]
for r in w.val:
 a=w.prepare(r,w.scale); assert a['coverage']>=.8;measured=a['measured'].sum();flat=[];graded=[]
 for k in range(0,len(U),256):
  sl=slice(k,k+256);work=c[sl,None]*a['roll']+drag[sl,None]*a['drag']+a['inertia'];flat.extend((np.maximum(work,0)/eta[sl,None]+aux[sl,None]*a['dt']).sum(axis=1)/3600);work+=a['grade'];graded.extend((np.maximum(work,0)/eta[sl,None]+np.minimum(work,0)*regen[sl,None]+aux[sl,None]*a['dt']).sum(axis=1)/3600)
 for tag,arr in [('flat_no_regen',flat),('grade_partial_regen',graded)]:
  q=np.quantile(arr,[.05,.5,.95]);out.append([r['name'],r['date'],r['loaded'],a['coverage'],measured,tag,*q,int(q[0]<=measured<=q[2])])
f=pd.DataFrame(out,columns=['trip','date','loaded','retained_fraction','measured_DC_link_net_Wh','variant','p05_Wh','median_Wh','p95_Wh','covered']);f.to_csv(O/'S4_esogu_coverage.csv',index=False);print(f.groupby('variant').covered.agg(['sum','count','mean']).to_string());print(f[~f.covered.astype(bool)].to_string(index=False))
