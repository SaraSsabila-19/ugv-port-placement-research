import pathlib,json,numpy as np,pandas as pd
from scipy.stats import qmc
from s4_nominal_harness import build
D=pathlib.Path(__file__).parent;I=D/'inputs';O=D/'outputs';p=next(iter(json.loads((I/'parameter_sets.json').read_text()).values()));source=(D/'backend_source.py').read_bytes();v=pd.read_csv(O/'vehicle_metadata.csv.gz');F=np.load(O/'vehicle_features.npz')['features'];Z=np.column_stack((F[:,3:8],F[:,1]));idx=(v.stage=='W5CD')&(v.soc==.5);G=Z[idx].mean(axis=0);N=v.loc[idx,'nondrive_Wh'].mean();lo=np.array([750,60,.006,.6,.75,50,.65,1000,.7,.85]);hi=np.array([1000,100,.04,1.6,.95,250,1,1500,.95,.95]);X=lo+(hi-lo)*qmc.Sobol(20,scramble=True,seed=8400).random_base2(14)[:,:10];m,ps,c,d,e,a,*_=X.T;coef=np.array([m*c*9.81,ps*c*9.81,m,ps,d,a*e]).T/(e[:,None]*3600);l=pd.read_csv(I/'leg_types.csv',float_precision='round_trip');l=l[l.distance_m>0];sample=pd.concat([g.iloc[np.unique(np.linspace(0,len(g)-1,128).astype(int))] for _,g in l.groupby('mass_inferred_kg')]);env,eng=build(source,p);out=[];pars=[]
for tag,q in [('median',.5),('p90',.9)]:
 energy=coef@G+N;row=X[np.argmin(abs(energy-np.quantile(energy,q)))];m,ps,c,d,e,a,*_=row;pars.append([tag,*row]);pp=dict(p,UGV_C_RR=float(c),UGV_C_D=float(d/2),UGV_ETA=float(e),UGV_DRIVING_AUX_POWER_W=float(a));env2,eng2=build(source,pp)
 for r in sample.itertuples():
  distance=float(r.distance_m);mass=float(r.mass_inferred_kg);occ=(mass-825)/80;new_mass=m+ps*occ;leg=env['_leg'](eng,0,distance,mass);fixed=sum(max(0,new_mass*(1.2*z.acceleration+9.81*c)+.5*1.23*d*z.speed**2)*z.distance/(e*3600)+a*z.duration/3600 for z in leg.phases)
  try:
   alt=env2['_leg'](eng2,0,distance,new_mass);out.append([tag,r.leg_type_id,distance,mass,fixed,alt.energy,leg.duration,alt.duration,'PASS'])
  except (RuntimeError,ValueError) as exc:out.append([tag,r.leg_type_id,distance,mass,fixed,np.nan,leg.duration,np.nan,type(exc).__name__])
  eng.leg_cache.clear();eng2.leg_cache.clear()
f=pd.DataFrame(out,columns=['scenario','leg_type_id','distance_m','nominal_mass','fixed_motion_Wh','adjusted_engine_Wh','nominal_duration_s','adjusted_duration_s','status']);f.to_csv(O/'S4_adjusted_motion_check.csv',index=False);pd.DataFrame(pars,columns=['scenario','empty_mass','passenger_mass','Crr','CdA','traction_efficiency','base_driving_aux','capacity_factor','charger_DC','battery_charge_efficiency','charger_ACDC_efficiency']).to_csv(O/'S4_adjusted_motion_parameters.csv',index=False)
for k,g in f.groupby('scenario'):
 rel=(g.fixed_motion_Wh-g.adjusted_engine_Wh)/g.adjusted_engine_Wh;print(k,len(g),g.status.value_counts().to_dict(),'median signed %',rel.median()*100,'max abs %',abs(rel).max()*100,'p95 abs %',abs(rel).quantile(.95)*100,'max time diff',abs(g.nominal_duration_s-g.adjusted_duration_s).max())
