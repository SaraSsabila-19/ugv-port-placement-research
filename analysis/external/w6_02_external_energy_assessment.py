"""Exploratory cross-season external DC-link energy assessment. No W5 edits."""
import json, hashlib, zipfile, io, pathlib, numpy as np, pandas as pd
from scipy.optimize import least_squares
from scipy.signal import savgol_filter
from scipy.ndimage import median_filter
from collections import Counter
D=pathlib.Path(__file__).resolve().parent
Z=D/'ESOGU-ML5EV-v1.0.0(1).zip'
EXCLUDE={'25UMW2':'ambiguous duplicate','35UCW1':'ambiguous duplicate','25LCW2':'minute resolution','35LCW2':'prolonged simultaneous sensor holds (120 samples)'}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def runs():
    out=[]
    with zipfile.ZipFile(Z) as z:
        assert z.testzip() is None
        for n in z.namelist():
            if not n.endswith('.csv'):continue
            name=pathlib.Path(n).stem
            if name in EXCLUDE:continue
            d=pd.read_csv(z.open(n)); t=pd.to_datetime(d.Time_Stamp); dt=t.diff().dt.total_seconds().to_numpy()[1:]
            v=d.vehicle_speed.to_numpy()/3.6; x=d.DC_Link_Voltage.to_numpy()*d.DC_Link_Current.to_numpy()
            cols=['vehicle_speed','DC_Link_Current','DC_Link_Voltage','Speed_Measured','Torque_Measured']
            eq=d[cols].eq(d[cols].shift()).all(axis=1); sz=eq.groupby((~eq).cumsum()).transform('size').to_numpy(); stale=sz>=5
            ok=(dt==1)&~stale[:-1]&~stale[1:]&np.isfinite(v[:-1])&np.isfinite(v[1:])&np.isfinite(x[:-1])&np.isfinite(x[1:])&(v[:-1]>=0)&(v[1:]>=0)&(v[:-1]<=60/3.6)&(v[1:]<=60/3.6)
            h=savgol_filter(median_filter(d.altitude.to_numpy(),size=5,mode='nearest'),15,2,mode='interp')
            rawdist=np.sum((v[:-1]+v[1:])/2*dt)
            odo=(d.Odometer.iloc[-1]-d.Odometer.iloc[0])*1000
            out.append(dict(name=name,split='development' if name.endswith('S') else 'validation',date=str(t.iloc[0].date()),loaded=name[2]=='L',dt=dt,v=v,p=x,h=h,ok=ok,rawdist=rawdist,odo=odo,stale=int(stale.sum())))
    return out
R=runs(); dev=[r for r in R if r['split']=='development']; val=[r for r in R if r['split']=='validation']; assert not set(r['date'] for r in dev)&set(r['date'] for r in val)
scale=sum(r['odo'] for r in dev)/sum(r['rawdist'] for r in dev)
def prepare(r,s,extra=0,load=300):
    dt=r['dt']; v=r['v']*s; vbar=(v[:-1]+v[1:])/2; ds=vbar*dt; dz=np.diff(r['h']); dz=np.where(vbar<1,0,dz)
    # grade slope inferred from smoothed altitude; bound extremes only by dropping intervals, never target-based.
    ok=r['ok']&(np.abs(np.diff(v)/dt)<=4)&(np.abs(dz)<=.25*np.maximum(ds,1))
    mass=700+extra+load*r['loaded'];
    rolling=mass*9.81*ds[ok]; drag=.5*1.23*.5*2*vbar[ok]**2*ds[ok]; inertia=.5*1.2*mass*np.diff(v*v)[ok]; grade=mass*9.81*dz[ok]; p=(r['p'][:-1]+r['p'][1:])/2; measured=p[ok]*dt[ok]/3600
    return dict(roll=rolling,drag=drag,inertia=inertia,grade=grade,dt=dt[ok],ds=ds[ok],measured=measured,coverage=float(dt[ok].sum()/dt.sum()))
def predict(a,params,grade=False,regen=False):
    c,offset,eta_r=params; w=c*a['roll']+a['drag']+a['inertia']+(a['grade'] if grade else 0); return (np.maximum(w,0)/.9+(np.minimum(w,0)*eta_r if regen else 0)+offset*a['dt'])/3600

def assess(s,extra=0,load=300):
    A={r['name']:prepare(r,s,extra,load) for r in R}; train=[A[r['name']] for r in dev]; test=[A[r['name']] for r in val]; assert min(a['coverage'] for a in A.values())>=.8
    y=np.array([a['measured'].sum() for a in train]); fits={}; configs={'E0_nominal':(.012,50,0),'E0_fitted':None,'grade_regen_fitted':None}
    for key,g,re in [('E0_fitted',False,False),('grade_regen_fitted',True,True)]:
        def residual(p):
            par=(*p,0) if not re else p
            return np.array([(predict(a,par,g,re).sum()-a['measured'].sum())/max(abs(a['measured'].sum()),1) for a in train])
        p=least_squares(residual,[.012,50,.5] if re else [.012,50],bounds=([.005,0,0],[.04,500,.9]) if re else ([.005,0],[.04,500]),loss='soft_l1',f_scale=.1).x
        configs[key]=tuple(p) if re else (*p,0)
    rate=sum(y)/sum(a['ds'].sum()/1000 for a in train)
    rows=[]
    for r in R:
        a=A[r['name']]; row=dict(file=r['name'],partition=r['split'],date=r['date'],loaded=r['loaded'],retained_seconds=float(a['dt'].sum()),coverage=a['coverage'],stale_samples=r['stale'],distance_km=float(a['ds'].sum()/1000),measured_net_Wh=float(a['measured'].sum()),measured_negative_Wh=float(-np.minimum(a['measured'],0).sum()))
        row['distance_only']=rate*row['distance_km']
        for k,p in configs.items(): row[k]=float(predict(a,p,k=='grade_regen_fitted',k=='grade_regen_fitted').sum())
        rows.append(row)
    df=pd.DataFrame(rows); metrics={}
    for split in ['development','validation']:
        f=df[df.partition==split]; metrics[split]={}
        for k in ['distance_only',*configs]:
            e=f[k]-f.measured_net_Wh; metrics[split][k]={'MAE_Wh':float(abs(e).mean()),'RMSE_Wh':float(np.sqrt((e**2).mean())),'bias_Wh':float(e.mean()),'MAPE_percent':float((abs(e)/f.measured_net_Wh.abs()).mean()*100)}
    return df,{'speed_scale':s,'mass_unloaded_kg':700+extra,'mass_loaded_kg':700+extra+load,'parameters':{k:list(map(float,p)) for k,p in configs.items()},'distance_baseline_Wh_per_km':float(rate),'metrics':metrics}
if __name__=='__main__':
    df,main=assess(scale); _,raw=assess(1); _,mass=assess(scale,75); _,mass2=assess(scale,0,350)
    report={'status':'EXPLORATORY_EXTERNAL_ASSESSMENT_NOT_TARGET_PLATFORM_VALIDATION','source_sha256':sha(Z),'exclusions':EXCLUDE,'development_files':len(dev),'validation_files':len(val),'development_dates':sorted(set(r['date'] for r in dev)),'validation_dates':sorted(set(r['date'] for r in val)),'retained_seconds':float(df.retained_seconds.sum()),'min_coverage':float(df.coverage.min()),'mean_coverage':float(df.coverage.mean()),'measured_net_Wh':float(df.measured_net_Wh.sum()),'main':main,'uncorrected_speed_sensitivity':raw,'driver_mass_sensitivity':mass,'350kg_payload_sensitivity':mass2,'limitations':['DC link not complete battery terminal power','fixed source drag and efficiencies not externally measured','speed scale estimated from development odometer, no per-test calibration','GPS altitude smoothed offline, not online prediction','cross-season evaluation exploratory; prior descriptive inspection of all logs','same route and vehicle, few recording dates','excluded sensor intervals not reconstructed','charging status OFF; no charging validation','W5 source/results unchanged']}
    df.to_csv(D/'W6_02_EXTERNAL_ENERGY_PER_TRIP.csv',index=False)
    (D/'W6_02_EXTERNAL_ENERGY_ASSESSMENT.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2))
