from pathlib import Path
import argparse, json, hashlib, shutil
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from scipy.stats import t

p=argparse.ArgumentParser(); p.add_argument('--source',type=Path,required=True); p.add_argument('--output',type=Path,required=True); a=p.parse_args(); src=a.source; out=a.output
out.mkdir(exist_ok=True,parents=True)
for k in ['figures','tables','figure_data']: (out/k).mkdir(exist_ok=True)
inputs=['primary_analysis.json','endpoint_table.json','campaign_summary.json','W5_FINAL_ACCEPTANCE_REPORT.json','W5_MECHANISM_PER_RUN.csv','W5_MECHANISM_INTEGRITY_AUDIT.json','W6_02_EXTERNAL_ENERGY_ASSESSMENT.json','W6_02_EXTERNAL_ENERGY_PER_TRIP.csv','W6_03_DEMAND_BENCHMARK.json','W6_04_ALLOCATION_SUMMARIES.csv','W5_CONFIRMATORY_PROTOCOL_REVIEW_DRAFT.md','W6_05_SCIENTIFIC_CLAIM_AUDIT.md']
def read(name): return json.loads((src/name).read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def csv(df,name,folder='tables'): df.to_csv(out/folder/(name+'.csv'),index=False,float_format='%.12g')
acc=read(inputs[3]); analysis=read(inputs[0]); endpoints=read(inputs[1]); runs=pd.read_csv(src/inputs[4]); assert len(runs)==len(endpoints)==7248 and runs.id.is_unique
for n in inputs[:3]: assert sha(src/n)==acc[n.removesuffix('.json')+'_sha256']
by={r['id']:r for r in endpoints}; assert set(runs.id)==set(by)
for r in runs.itertuples():
 e=by[r.id]; j=e['job']; assert e['archive_validated'] and not e['synthetic'] and e['completed_requests']+e['unserved_requests']==j['requests']; assert abs(r.loss_pp-100*e['unserved_requests']/j['requests'])<1e-9
 for k in ['network','stage','scenario','algorithm','requests','soc','seed','seed_index','fleet_id','port_id','policy']: assert getattr(r,k)==j[k],(r.id,k)
assert runs.groupby('stage').size().to_dict()=={'W5B':3456,'W5CD':3024,'W5E':768}
assert runs.seed.nunique()==154
# independently reconstruct predeclared contrasts from endpoint-derived loss
records=[]; seedrows=[]; cells=runs.groupby(['stage','network','scenario','algorithm','requests','soc','policy','fleet_id','port_id'],as_index=False).agg(n=('id','size'),loss_pp=('loss_pp','mean'),queue_s=('queue_s','mean'),shutdowns=('shutdowns','mean'),grid_Wh=('grid_Wh','mean'),grants=('grants','mean'),wait_s=('wait_s','mean'),duration_s=('duration_s','mean')); csv(cells,'S1_all_factorial_cells')
for net in ['UTP','UM']:
 b=runs[(runs.stage=='W5B')&(runs.network==net)].pivot(index=['seed_index','scenario','algorithm'],columns=['fleet_id','port_id'],values='loss_pp')
 v=.5*(b['Fplus','Pminus']-b['Fplus','Pplus']+b['Fminus','Pplus']-b['Fminus','Pminus']); vals={'W5B_mismatch':v.groupby('seed_index').mean()}
 for st in ['W5CD','W5E']:
  d=runs[(runs.stage==st)&(runs.network==net)].pivot(index=['seed_index','scenario','requests','soc','policy'],columns=['fleet_id','port_id'],values='loss_pp')
  j=(d['Fplus','P0']-d['Fplus','Pplus'])-(d['F0','P0']-d['F0','Pplus']); j=j.groupby(['seed_index','requests','soc','policy']).mean()
  if st=='W5CD':
   z=j.unstack(['requests','soc','policy']); f=lambda d,s:z[d,s,'baseline_time']; vals['W5CD_SOC_moderation']=sum(f(d,.75)-f(d,.25) for d in [100,150,200])/3; vals['W5CD_demand_moderation']=sum(f(200,s)-f(100,s) for s in [.25,.5,.75])/3; vals['W5CD_joint_secondary']=f(200,.75)-f(200,.25)-f(100,.75)+f(100,.25)
  else:
   z=j.unstack('policy'); vals['W5E_policy_moderation']=(z.queue_pressure_draft-z.baseline_time).groupby('seed_index').mean()
 for key,x in vals.items():
  r=analysis[key+'|'+net]; n=len(x); mean=x.mean(); sd=x.std(ddof=1); se=sd/np.sqrt(n); hw=t.ppf(1-.05/(2*r['family_size']),n-1)*se
  np.testing.assert_allclose(x.values,r['seed_values_pp'],atol=1e-10,rtol=0); np.testing.assert_allclose([mean,sd,se,mean-hw,mean+hw],[r['mean_pp'],r['sd_pp'],r['se_pp'],*r['ci95_familywise_pp']],atol=1e-10,rtol=0)
  records.append(dict(contrast=key,network=net,n=n,family_size=r['family_size'],mean_pp=mean,sd_pp=sd,se_pp=se,ci_low_pp=mean-hw,ci_high_pp=mean+hw,role='Secondary' if 'secondary' in key else 'Primary'))
  seedrows.extend(dict(contrast=key,network=net,seed_index=i,value_pp=v) for i,v in x.items())
res=pd.DataFrame(records);csv(res,'T2_confirmatory_estimates');csv(pd.DataFrame(seedrows),'S2_seed_contrasts')
# style for print, accessible blue and orange, markers for networks
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.labelsize':9,'axes.titlesize':10,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'ps.fonttype':42,'figure.dpi':150,'savefig.dpi':600,'axes.grid':False,'legend.frameon':False})
blue='#17649b'; orange='#b34c16'; grey='#6b7280'; gallery=PdfPages(out/'FIGURE_PREVIEW.pdf'); caps=[]
def save(fig,num,caption):
 fig.savefig(out/'figures'/f'{num}.pdf',bbox_inches='tight',pad_inches=.08);fig.savefig(out/'figures'/f'{num}.png',bbox_inches='tight',pad_inches=.08,dpi=600);gallery.savefig(fig,bbox_inches='tight',pad_inches=.15);plt.close(fig);caps.append((num,caption))
# F1 forest
order=['W5B_mismatch','W5CD_SOC_moderation','W5CD_demand_moderation','W5E_policy_moderation','W5CD_joint_secondary']; labels=['Mismatch','SOC moderation','Demand moderation','Policy moderation','Joint moderation (secondary)']; fig,ax=plt.subplots(figsize=(7.0,3.6));
for i,k in enumerate(order):
 for net,off,col,m in [('UTP',-.15,blue,'o'),('UM',.15,orange,'s')]:
  r=res[(res.contrast==k)&(res.network==net)].iloc[0]; ax.errorbar(r.mean_pp,i+off,xerr=[[r.mean_pp-r.ci_low_pp],[r.ci_high_pp-r.mean_pp]],fmt=m,color=col,capsize=3,ms=4.5,label=net if i==0 else None)
ax.axvline(0,color='0.5',ls='--',lw=.8);ax.axhline(3.5,color='0.75',lw=.7);ax.set_yticks(range(5),labels);ax.invert_yaxis();ax.set_xlabel('Effect on unserved-request contrast (percentage points)');ax.legend(loc='upper left',ncol=2);fig.tight_layout();csv(res,'F1_confirmatory','figure_data');save(fig,'F1_confirmatory','Prespecified contrasts by network. Points are seed-level means; whiskers are two-sided Bonferroni-adjusted 95% t intervals within each named family (W5B and W5E: 2; W5CD primary: 4; W5CD secondary: 2). The lower row is secondary. Effects are differences of distinct contrasts, not directly comparable absolute service rates. n = 32, 21, 24 seeds/network for W5B, W5CD, W5E respectively.')
# F2 all 9 cells
b=runs[runs.stage=='W5B']; mat=b.groupby(['network','fleet_id','port_id']).loss_pp.agg(['mean','size']).reset_index();csv(mat,'F2_allocation_cells','figure_data');csv(mat,'T3_allocation_cells');fig,axs=plt.subplots(1,2,figsize=(7,3.15),layout='constrained');
for ax,net in zip(axs,['UTP','UM']):
 m=mat[mat.network==net].pivot(index='fleet_id',columns='port_id',values='mean').reindex(index=['F0','Fplus','Fminus'],columns=['P0','Pplus','Pminus']); im=ax.imshow(m,vmin=m.values.min(),vmax=m.values.max(),cmap='Blues');ax.set_xticks(range(3),['2/2/2','1/2/3','3/2/1']);ax.set_yticks(range(3),['4/4/4','2/4/6','6/4/2']);ax.set_xlabel('Ports');ax.set_ylabel('Fleet');ax.set_title(net+' (unserved %)');
 for i in range(3):
  for j in range(3): ax.text(j,i,f'{m.iloc[i,j]:.2f}',ha='center',va='center',color='white' if m.iloc[i,j]>(m.values.min()+m.values.max())/2 else 'black',fontweight='bold' if i==j else 'normal')
 fig.colorbar(im,ax=ax,shrink=.72,pad=.02)
save(fig,'F2_allocation_cells','Mean unserved percentage across 192 simulations per cell (32 seeds, three scenarios and two algorithms) at 25% SOC and 150 requests. Bold diagonal denotes proportional allocations. Separate colour scales highlight within-network patterns; absolute percentages are printed. Descriptive, not a nine-cell significance test.')
# F3 regime effects
cd=runs[runs.stage=='W5CD']; jj=cd.pivot(index=['network','seed_index','scenario','requests','soc'],columns=['fleet_id','port_id'],values='loss_pp'); jj=((jj['Fplus','P0']-jj['Fplus','Pplus'])-(jj['F0','P0']-jj['F0','Pplus'])).rename('J_pp').reset_index(); jmean=jj.groupby(['network','requests','soc'],as_index=False).J_pp.mean(); extra=cd.groupby(['network','requests','soc'],as_index=False).agg(loss_pp=('loss_pp','mean'),shutdowns=('shutdowns','mean'),queue_s=('queue_s','mean'),n=('id','size')); regime=jmean.merge(extra);csv(regime,'F3_regimes','figure_data');csv(regime,'T4_regimes');fig,axs=plt.subplots(1,2,figsize=(7,3),sharey=True,layout='constrained');
for ax,net in zip(axs,['UTP','UM']):
 for demand,col,m in [(100,grey,'o'),(150,blue,'s'),(200,orange,'^')]:
  x=regime[(regime.network==net)&(regime.requests==demand)].sort_values('soc');ax.plot(x.soc*100,x.J_pp,marker=m,color=col,label=str(demand),lw=1.4)
 ax.set_xticks([25,50,75]);ax.axhline(0,ls='--',lw=.7,color='0.5');ax.set_title(net);ax.set_xlabel('Initial SOC (%)')
axs[0].set_ylabel('Fleet–port interaction J (pp)');axs[1].legend(title='Requests');save(fig,'F3_regimes','Mean four-cell interaction J by initial SOC and demand (21 matched seeds/network; two scenarios). J = [L(F+,P0) − L(F+,P+)] − [L(F0,P0) − L(F0,P+)]. Curves connect tested discrete levels only; no continuous threshold or equivalence claim.')
# F4 mechanism
bb=b[b.fleet_id.isin(['Fplus','Fminus']) & b.port_id.isin(['Pplus','Pminus'])].copy();bb['alignment']=np.where(bb.fleet_id.str[1:]==bb.port_id.str[1:],'Aligned','Opposing');bb['queue_vehicle_min']=bb.queue_s/60;bb['grid_kWh']=bb.grid_Wh/1000; diag=bb.groupby(['network','alignment'],as_index=False).agg(n=('id','size'),loss_pp=('loss_pp','mean'),queue_vehicle_min=('queue_vehicle_min','mean'),grants=('grants','mean'),grid_kWh=('grid_kWh','mean'),shutdowns=('shutdowns','mean'),wait_s=('wait_s','mean'));csv(diag,'F4_mismatch_diagnostics','figure_data');csv(diag,'T5_mismatch_diagnostics');fig,axs=plt.subplots(1,2,figsize=(7,3),layout='constrained');
for ax,k,lab in zip(axs,['queue_vehicle_min','shutdowns'],['Queue burden (vehicle-min/episode)','Low-energy shutdowns per episode']):
 for i,(align,c,h) in enumerate([('Aligned',blue,''),('Opposing',orange,'//')]):
  x=diag[diag.alignment==align].set_index('network').loc[['UTP','UM']];ax.bar(np.arange(2)+(i-.5)*.34,x[k],width=.32,color=c,label=align)
 ax.set_xticks([0,1],['UTP','UM']);ax.set_ylabel(lab);ax.set_ylim(bottom=0)
axs[0].set_ylim(0,axs[0].get_ylim()[1]*1.22);axs[0].legend(loc='upper left');save(fig,'F4_mismatch_diagnostics','Descriptive means for aligned and opposing concentrated W5B allocations (384 episodes per network/alignment). Cumulative queue burden and shutdown counts depend on episode duration. Consistent operational patterns support but do not prove a causal mechanism.')
# F5 policy
we=runs[runs.stage=='W5E'].copy();we['queue_vehicle_min']=we.queue_s/60;we['grid_kWh']=we.grid_Wh/1000;pol=we.groupby(['network','policy'],as_index=False).agg(n=('id','size'),loss_pp=('loss_pp','mean'),queue_vehicle_min=('queue_vehicle_min','mean'),grid_kWh=('grid_kWh','mean'),shutdowns=('shutdowns','mean'),wait_s=('wait_s','mean'));csv(pol,'F5_policy_diagnostics','figure_data');csv(pol,'T6_policy_diagnostics');fig,axs=plt.subplots(1,2,figsize=(7,3.15),layout='constrained');
for ax,k,lab in zip(axs,['queue_vehicle_min','loss_pp'],['Queue burden (vehicle-min/episode)','Unserved requests (%)']):
 for i,(policy,c,h) in enumerate([('baseline_time',blue,''),('queue_pressure_draft',orange,'//')]):
  x=pol[pol.policy==policy].set_index('network').loc[['UTP','UM']];bars=ax.bar(np.arange(2)+(i-.5)*.34,x[k],width=.32,color=c,label=['Baseline','Queue pressure'][i]);ax.bar_label(bars,fmt='%.2f',padding=2,fontsize=8)
 ax.set_xticks([0,1],['UTP','UM']);ax.set_ylabel(lab);ax.set_ylim(0,ax.get_ylim()[1]*1.22)
axs[0].legend(loc='upper left');save(fig,'F5_policy_diagnostics','Descriptive W5E means across four allocation cells, two scenarios and 24 seeds per network (192 episodes per policy/network). Queue reduction does not imply service improvement; policy main effects are not prespecified confirmatory contrasts.')
# F6 external energy assessment aggregate only
eng=read(inputs[6]); metrics=eng['main']['metrics']; names=['distance_only','E0_nominal','E0_fitted','grade_regen_fitted']; en=pd.DataFrame([dict(partition=part,model=k,**v) for part,m in metrics.items() for k,v in m.items()]); csv(en,'T7_external_energy_metrics');csv(en,'F6_external_energy','figure_data');trip=pd.read_csv(src/inputs[7]);assert len(trip)==31 and (trip.partition=='validation').sum()==19
for k in names:
 x=trip[trip.partition=='validation']; er=x[k]-x.measured_net_Wh; np.testing.assert_allclose([np.abs(er).mean(),np.sqrt((er**2).mean()),er.mean(),100*np.abs(er/x.measured_net_Wh).mean()],[metrics['validation'][k][m] for m in ['MAE_Wh','RMSE_Wh','bias_Wh','MAPE_percent']],atol=1e-9)
fig,ax=plt.subplots(figsize=(6.8,3.2),layout='constrained');v=en[en.partition=='validation'].set_index('model').loc[names];bars=ax.bar(range(4),v.MAE_Wh,color=[grey,grey,blue,orange]);ax.bar_label(bars,fmt='%.2f',padding=3);ax.set_xticks(range(4),['Distance only','Nominal E0\nanalogue','Fitted E0\nanalogue','Grade + regen\nfitted']);ax.set_ylabel('Validation MAE (Wh/test)');ax.set_ylim(0,100);save(fig,'F6_external_energy','External trajectory-energy assessment using ESOGU-ML5EV: 12 summer development tests and 19 winter validation tests (three validation dates). MAE is calculated on retained intervals of each driving test against measured net DC-link energy. Adapted formulation and different vehicle; not target battery or charger validation. Exploratory split after preliminary inspection.')
# F7 demand exposure
h=read(inputs[8]); rates=h['sets']; allrate=rates['all_records']['nominal_rate_records_per_vehicle_hour']; accepted=rates['accepted_final']['nominal_rate_records_per_vehicle_hour']; sched=rates['all_records']['scheduled_sensitivity']; de=pd.DataFrame([('Hamburg accepted/final',accepted,'external'),('Hamburg all records',allrate,'external'),('Hamburg schedule 1+3',sched['13']['rate_records_per_scheduled_vehicle_hour'],'external'),('Hamburg schedule 1+2',sched['12']['rate_records_per_scheduled_vehicle_hour'],'external')]+[(f'W5 {k} requests',v,'simulation') for k,v in h['W5_rates_per_initial_vehicle_hour'].items()],columns=['condition','rate','source']);csv(de,'T8_demand_benchmark');csv(de,'F7_demand_benchmark','figure_data');fig,ax=plt.subplots(figsize=(6.8,3.4),layout='constrained');bars=ax.barh(de.condition,de.rate,color=[grey]*4+[blue]*3);ax.bar_label(bars,fmt='%.2f',padding=3,fontsize=8);ax.invert_yaxis();ax.set_xlim(0,39);ax.set_xlabel('Records or requests per vehicle-hour');save(fig,'F7_demand_benchmark','External Hamburg booking records versus simulated W5 request intensity. Hamburg denominators use nominal active or scheduled vehicle exposure; W5 uses 12 initially assigned vehicles and a 0.5 h request-generation period. Different demand semantics, operating environment and availability; context only, not a direct validation.')
# F8 guidance
al=pd.read_csv(src/inputs[9]); al=al[(al.aggregation=='stage|network|fleet_id|policy|soc')&(al.stage=='W5E')&(al.fleet_id=='Fplus')];assert len(al)==4;g=al[['network','policy','seeds','blocks','mean_uniform_minus_aligned_pp','wins','ties','losses']];csv(g,'F8_guidance','figure_data');csv(g,'T9_policy_guidance');fig,ax=plt.subplots(figsize=(6.4,2.9),layout='constrained');
for i,(policy,c,m) in enumerate([('baseline_time',blue,'o'),('queue_pressure_draft',orange,'s')]):
 x=g[g.policy==policy].set_index('network').loc[['UTP','UM']];ax.scatter(x.mean_uniform_minus_aligned_pp,np.arange(2)+(i-.5)*.17,c=c,marker=m,s=35,label=['Baseline','Queue pressure'][i]);
ax.axvline(0,ls='--',color='0.5');ax.set_yticks([0,1],['UTP','UM']);ax.invert_yaxis();ax.set_xlabel('Uniform minus proportional unserved (pp)');ax.legend(loc='upper center',ncol=2,bbox_to_anchor=(.5,1.14));ax.set_xlim(-1.3,.9);save(fig,'F8_guidance','Retrospective mean difference between uniform and fleet-proportional ports under W5E for fleet 2/4/6. Positive values favour proportional allocation; negative values favour uniform. 24 seeds and two scenarios per network/policy. No new confirmatory inference; only three of ten possible positive port vectors were assessed in W5B.')
gallery.close()
# Design table and editable manuscript tables
spec=pd.DataFrame([['W5B',3456,32,9,'Nominal, academic, hostel','Greedy, Hungarian','150','25','Baseline'],['W5CD',3024,21,4,'Nominal, academic','Greedy','100,150,200','25,50,75','Baseline'],['W5E',768,24,4,'Nominal, academic','Greedy','150','25','Baseline, queue pressure']],columns=['stage','runs','seeds_per_network','allocation_cells','scenarios','dispatch','requests','initial_SOC_pct','policy']);csv(spec,'T1_design');
with (out/'CAPTIONS.md').open('w') as f:
 f.write('# Figure captions (manuscript draft)\n\n');
 for num,cap in caps:f.write(f'## {num}\n{cap}\n\n')
with (out/'MANUSCRIPT_TABLES.md').open('w') as f:
 f.write('# Manuscript tables — W6.06\n\nAll tables are derived from the frozen campaign or clearly marked external assessments. Decimal rounding here is for presentation only; CSVs retain additional precision.\n\n')
 for title,df in [('T1 — Approved confirmatory design',spec),('T2 — Prespecified contrasts (pp)',res),('T3 — W5B allocation means (descriptive)',mat),('T4 — W5CD regime summaries (descriptive)',regime),('T5 — Mismatch diagnostics (descriptive)',diag),('T6 — Policy diagnostics (descriptive)',pol),('T7 — External energy assessment',en),('T8 — External demand contextualisation',de),('T9 — Retrospective guidance',g)]:
  f.write('## '+title+'\n\n'+df.to_markdown(index=False,floatfmt='.3f')+'\n\n')
manifest={'status':'W6_06_PUBLICATION_RESULTS_GENERATED','release_sha256':acc['release_sha256'],'source_sha256':{n:sha(src/n) for n in inputs},'endpoint_rows_checked':len(runs),'contrasts_recomputed':len(res),'factorial_cells':len(cells),'figures':len(caps),'new_simulations':0,'figure_sources':{'F1':'primary_analysis.json + endpoint_table.json + W5_MECHANISM_PER_RUN.csv','F2-F5':'W5_MECHANISM_PER_RUN.csv','F6':'W6_02_EXTERNAL_ENERGY_ASSESSMENT.json + W6_02_EXTERNAL_ENERGY_PER_TRIP.csv','F7':'W6_03_DEMAND_BENCHMARK.json','F8':'W6_04_ALLOCATION_SUMMARIES.csv'},'versions':{'numpy':np.__version__,'pandas':pd.__version__,'matplotlib':matplotlib.__version__}}
(out/'SOURCE_PROVENANCE.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps({k:manifest[k] for k in ['status','endpoint_rows_checked','contrasts_recomputed','factorial_cells','figures']},indent=2))
