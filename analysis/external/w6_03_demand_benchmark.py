"""W6.03: descriptive external request-log benchmark, not realized demand validation.
Run: python w6_03_demand_benchmark.py [input/output directory]
Requires pandas, numpy. Local timestamps as supplied; public trial 2021-09-21--10-31.
"""
import hashlib,json,sys
from pathlib import Path
import pandas as pd
import numpy as np
D=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent
P=D/'passenger-requests.csv'; O=D/'operation-times.csv'
expected={P:'9a88ce7b5d3b91fce28ba48ea8d741df',O:'e225270ef1328503886990e08a1d8f7a'}
for f,h in expected.items():
    if hashlib.md5(f.read_bytes()).hexdigest()!=h: raise ValueError(f'Publisher hash mismatch: {f}')
p=pd.read_csv(P); o=pd.read_csv(O)
assert p.id.is_unique and not p.isna().any().any()
assert not o.duplicated().any()
p['request']=pd.to_datetime(p.timeOfRequest); p['departure']=pd.to_datetime(p.searchTime)
p['lead_min']=(p.departure-p.request).dt.total_seconds()/60
geo=pd.Series(True,index=p.index)
for col in ['requestedFrom','requestedTo']:
    xy=p[col].str.extract(r'^POINT \(([-\d.]+) ([-\d.]+)\)$').astype(float)
    geo &= xy[0].between(10.19,10.24)&xy[1].between(53.47,53.51)
valid=geo & (p.numberOfPassengers>0)&(p.lead_min>=0)
start=pd.Timestamp('2021-09-21'); end=pd.Timestamp('2021-11-01')
window=p.departure.between(start,end,inclusive='left')
broad=p.departure.between('2021-09-01',end,inclusive='left') & p.request.between('2021-09-01',end,inclusive='left')
s=p[window&valid].copy(); b=p[broad&valid].copy()
assert len(b)==2573
s['bin']=s.departure.dt.floor('30min'); s['booking_bin']=s.request.dt.floor('30min')
# Full advertised 08:30–19:30 windows, including zero-record days and bins.
bins=pd.DataFrame({'start': [d+pd.Timedelta(minutes=m) for d in pd.date_range(start,end-pd.Timedelta(days=1)) for m in range(510,1170,30)]})
# Schedule is weekly planning availability, not observed active vehicles.
for col in ['startTime','endTime']:
    o[col+'_min']=pd.to_timedelta(o[col]).dt.total_seconds()/60
for (day,v),g in o.groupby(['day','fleetVehicleId']):
    a=g.sort_values('startTime_min'); assert (a.endTime_min>a.startTime_min).all(); assert (a.startTime_min.iloc[1:].to_numpy()>=a.endTime_min.iloc[:-1].to_numpy()).all()
def overlap(t,ids):
    g=o[(o.day==t.day_name().upper())&o.fleetVehicleId.isin(ids)]
    m=t.hour*60+t.minute
    return np.maximum(0,np.minimum(m+30,g.endTime_min)-np.maximum(m,g.startTime_min)).sum()/60
bins['scheduled_vehicle_hours_12']=[overlap(t,[1,2]) for t in bins.start]
bins['scheduled_vehicle_hours_13']=[overlap(t,[1,3]) for t in bins.start]
bins['scheduled_vehicle_hours_all3']=[overlap(t,[1,2,3]) for t in bins.start]
keys=['requestedFrom','requestedTo','numberOfPassengers','searchTime']
sets={'all_records':s,'accepted_final':s[s.state.isin(['ACCEPTED','FINAL'])], 'nonnegative_leg_accepted_final':s[s.state.isin(['ACCEPTED','FINAL']) & (s.legId>=0)],'unique_od_time_count_signatures':s.drop_duplicates(keys)}
def stats(x):
    x=np.asarray(x,float); return dict(n=len(x),mean=float(x.mean()),median=float(np.median(x)),p95=float(np.quantile(x,.95)),max=float(x.max()),zeros=int((x==0).sum())) if len(x) else None
out={'status':'W6_03_EXTERNAL_DESCRIPTIVE_BENCHMARK_COMPLETE_NOT_DEMAND_VALIDATION','source_doi':'10.5281/zenodo.14831830','public_dates_source':'https://www.dekra.com/en/moin-moin-emoin-e-shuttle-in-the-test/','input_sha256':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in expected},'raw_rows':len(p),'raw_states':p.state.value_counts().to_dict(),'raw_unique_ids':p.id.nunique(),'schedule_rows':len(o),'schedule_vehicle_ids':sorted(o.fleetVehicleId.unique().tolist()),'screening':{'departure_window':'2021-09-21 to 2021-10-31 inclusive (public service); booking may precede launch','geo':'both requested points within exploratory lon 10.19–10.24 lat 53.47–53.51; not official polygon','other':'positive passenger count, nonnegative booking lead','public_window_raw':int(window.sum()),'public_window_screened':len(s),'broad_window_screened':len(b),'prelaunch_or_postend_departure_rows':int((~window).sum()),'public_window_exclusions':int((window&~valid).sum())},'nominal_two_active_vehicle_assumption':True,'schedule_sensitivity':'IDs 1+2 or 2+3 have same template; 1+3 alternative; schedules not actual vehicle logs','sets':{}}
for name,g in sets.items():
    v=g.groupby('bin').size(); bookings=g.groupby('booking_bin').size(); bins[name]=bins.start.map(v).fillna(0).astype(int)
    inside=g.bin.isin(bins.start); h=g[inside]; n=len(h); rate=n/(len(bins)*.5*2)
    rec={'records':len(g),'states':g.state.value_counts().to_dict(),'in_advertised_hours':n,'outside_advertised_hours':len(g)-n,'booking_lead_minutes':stats(g.lead_min),'lead_below_15_min':int((g.lead_min<15).sum()),'lead_within_8_min':int((g.lead_min<=8).sum()),'requested_departure_nonempty_bins_all_hours':stats(v),'booking_nonempty_bins_all_hours':stats(bookings),'advertised_halfhour_bins_all_including_zero':stats(bins[name]),'nominal_rate_records_per_vehicle_hour':rate,'exact_duplicate_rows_excluding_id':int(g.drop(columns=['id']).duplicated().sum()),'repeated_od_departure_party_signatures':int(g.duplicated(keys).sum()),'negative_leg_id':int((g.legId<0).sum()),'scheduled_sensitivity':{}}
    for pair in ['12','13','all3']:
        col='scheduled_vehicle_hours_'+pair
        pos=bins[col]>0
        rec['scheduled_sensitivity'][pair]={'scheduled_vehicle_hours':float(bins[col].sum()),'records_in_bins_with_positive_scheduled_exposure':int(bins.loc[pos,name].sum()),'records_in_zero_exposure_bins':int(bins.loc[~pos,name].sum()),'rate_records_per_scheduled_vehicle_hour':float(bins.loc[pos,name].sum()/bins[col].sum())}
    out['sets'][name]=rec
out['W5_rates_per_initial_vehicle_hour']={str(n):n/(12*.5) for n in [100,150,200]}
out['limits']=['Records are not unique passengers or confirmed trips; journeyId is a vehicle round-trip, legId a stop-to-stop leg, neither is a passenger identifier.','Signature collapse is a sensitivity only; distinct users can share a signature.','Accepted/final are recorded states, not observed boardings.','Schedule templates do not identify actual vehicle utilization or downtime.','W5 uses immediate requests and controlled loads, Hamburg advance bookings.','No frozen W5 data modified; no simulation executed.']
# Cast NumPy scalars for json.
(D/'W6_03_DEMAND_BENCHMARK.json').write_text(json.dumps(out,indent=2,default=lambda x:x.item(),allow_nan=False)+'\n')
bins.to_csv(D/'W6_03_DEMAND_HALFHOUR.csv',index=False)
print(json.dumps(out,indent=2,default=lambda x:x.item(),allow_nan=False))
