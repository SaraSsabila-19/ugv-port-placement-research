import numpy as np,pandas as pd,json,pathlib
from scipy.stats import qmc
D=pathlib.Path(__file__).parent;O=D/'outputs';v=pd.read_csv(O/'vehicle_metadata.csv.gz',float_precision='round_trip');F=np.load(O/'vehicle_features.npz')['features'];# x: mass, passenger, crr, cda, eta, aux, capacity, DC power, eta charge, eta grid
names=['empty_mass','passenger_mass','Crr','CdA','traction_efficiency','base_driving_aux','capacity_factor','charger_DC','battery_charge_efficiency','charger_ACDC_efficiency'];lo=np.array([750,60,.006,.6,.75,50,.65,1000,.7,.85]);hi=np.array([1000,100,.04,1.6,.95,250,1,1500,.95,.95]);nom=np.array([825,80,.012,1,.9,50,1,1500,.85,.9]);
# formula linear in fixed-motion sufficient statistics (positive phase signs checked).
def coeff(x,hvac):
 m,p,c,d,e,a,cap,dc,bc,gc=x.T;return np.array([m*c*9.81,p*c*9.81,m,p,d,(a+hvac)*e]).T/(e[:,None]*3600)
Z=np.column_stack((F[:,3:8],F[:,1]));nd=v.nondrive_Wh.to_numpy();np.testing.assert_allclose(Z@coeff(nom[None,:],0)[0]+nd,v.energy_consumed_Wh,atol=1e-6,rtol=0)
groups=[]
for (net,st,soc),idx in v.groupby(['network','stage','soc']).indices.items():groups.append((net,st,soc,idx))
G=np.array([Z[idx].mean(axis=0) for _,_,_,idx in groups]);N=np.array([nd[idx].mean() for _,_,_,idx in groups]);S=np.array([s for _,_,s,_ in groups]);
def evalx(x,hvac):
 E=coeff(x,hvac)@G.T+N;H=(9000*(S-.2))[None,:]*x[:,6,None]/E;T=E/((x[:,7]-50)*x[:,8])[:,None];grid=T*x[:,7,None]/x[:,9,None];return np.stack([E,H,T,grid],axis=2)
# 4,096 then 16,384 as convergence sensitivity; bootstrap pair rows (heuristic for scrambled QMC, not physical confidence).
metrics=['mean_withdrawal_Wh','initial_headroom_over_mean_withdrawal','ideal_bulk_hours','ideal_grid_Wh'];rows=[];summ=[];veh=[];rng=np.random.default_rng(8401)
U=qmc.Sobol(2*len(names),scramble=True,seed=8400).random_base2(14);X=lo+(hi-lo)*U[:,:10];Y=lo+(hi-lo)*U[:,10:];
for hvac in [0,800]:
 A=evalx(X,hvac);B=evalx(Y,hvac);AB=[]
 for j in range(10):
  C=X.copy();C[:,j]=Y[:,j];AB.append(evalx(C,hvac))
 AB=np.stack(AB,axis=1)
 for n in [4096,16384]:
  aa=A[:n];bb=B[:n];ab=AB[:n];var=np.var(np.concatenate([aa,bb]),axis=0,ddof=0);num=(aa[:,None]-ab)**2/2;st=num.mean(axis=0)/var;first=1-((bb[:,None]-ab)**2/2).mean(axis=0)/var
  # bootstrap ratio using pair resampling; 256 replicates, compute all columns together
  arr=np.concatenate([((aa+bb)/2).reshape(n,-1),((aa**2+bb**2)/2).reshape(n,-1),num.reshape(n,-1)],axis=1);weights=rng.multinomial(n,np.full(n,1/n),size=256).astype(float)/n;stats=weights@arr;k=var.size;vb=stats[:,k:2*k]-stats[:,:k]**2;bt=stats[:,2*k:].reshape(256,10,*var.shape)/vb.reshape(256,1,*var.shape);bounds=np.quantile(bt,[.025,.975],axis=0)
  for j,p in enumerate(names):
   for g,(net,stage,soc,idx) in enumerate(groups):
    for m,metric in enumerate(metrics):rows.append([n,hvac,net,stage,soc,metric,p,first[j,g,m],st[j,g,m],bounds[0,j,g,m],bounds[1,j,g,m]])
 for g,(net,stage,soc,idx) in enumerate(groups):
  values=A[:,g,0];quant=np.quantile(values,[.1,.5,.9]);j=int(np.argmin(abs(values-quant[2])));p=X[j].copy();p[6]=1 # isolate energy effect; evaluate full and reduced capacity separately
  e0=evalx(nom[None,:],0)[0,g,0];head0=9000*(soc-.2)/e0
  summ.append([hvac,net,stage,soc,len(idx),e0,*quant,head0,9000*(soc-.2)/quant[2],.65*9000*(soc-.2)/quant[2],1-(e0/quant[2]),*np.quantile(A[:,g,2],[.1,.5,.9])])
  for tag,par,h in [('nominal',nom,0),('p90_energy',p,hvac),('p90_energy_reduced_capacity',np.r_[p[:6],.65,p[7:]],hvac)]:
   e=Z[idx]@coeff(par[None,:],h)[0]+nd[idx];H=np.divide(9000*(soc-.2)*par[6],e,out=np.full(len(e),np.inf),where=e>0);veh.append([hvac,net,stage,soc,tag,len(idx),e.mean(),*np.quantile(H,[.1,.5,.9]),(H<1.2).mean(),(H<1).mean(),int((e==0).sum())])
cols=['base_n','HVAC_W','network','stage','SOC','metric','parameter','S1','ST','ST_low','ST_high'];out=pd.DataFrame(rows,columns=cols);out.to_csv(O/'S4_sobol_indices.csv',index=False);pd.DataFrame(summ,columns=['HVAC_W','network','stage','SOC','n_vehicle','nominal_mean_Wh','p10_mean_Wh','p50_mean_Wh','p90_mean_Wh','nominal_H_ratio_means','p90_H_nominal_capacity','p90_H_reduced_capacity','relative_H_reduction_nominal_capacity','bulk_hours_p10','bulk_hours_p50','bulk_hours_p90']).to_csv(O/'S4_group_quantiles.csv',index=False);pd.DataFrame(veh,columns=['HVAC_W','network','stage','SOC','scenario','n_vehicle','mean_Wh','H_p10','H_median','H_p90','fraction_H_below_1_2','fraction_H_below_1','zero_energy']).to_csv(O/'S4_headroom.csv',index=False)
wide=out[out.base_n==16384].assign(width=lambda x:x.ST_high-x.ST_low);print('max bootstrap width',wide.width.max(),'count > .05',(wide.width>.05).sum(),'of',len(wide));print(pd.read_csv(O/'S4_group_quantiles.csv').query("stage=='W5CD'").to_string(index=False));print('done')
