#!/usr/bin/env python3
"""Rebuild publication assets from verified copies; no simulator or VM access."""
from pathlib import Path
import json, hashlib, math
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.collections import LineCollection
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle, Circle
import networkx as nx
from shapely import wkt
from pyproj import Transformer
ROOT=Path(__file__).resolve().parent; S=ROOT/'sources'; F=ROOT/'figures'; T=ROOT/'tables'; F.mkdir(exist_ok=True);T.mkdir(exist_ok=True)
reg=json.loads((ROOT/'SOURCE_REGISTER.json').read_text());
for x in reg['source_files']: assert hashlib.sha256((S/x['file']).read_bytes()).hexdigest()==x['sha256'],x['file']
read=lambda f:pd.read_csv(S/f)
js=lambda f:json.loads((S/f).read_text())
contr=read('cross_network_contrasts.csv'); cell=read('absolute_cell_means.csv'); seeds=read('seed_contrasts.csv'); cohorts=read('cross_network_arrival_cohorts.csv'); cover=read('cross_network_depot_coverage.csv'); op=read('cross_network_operating_metrics.csv'); m8=read('M8_recomputed.csv'); strata=read('descriptive_strata.csv'); temporal=read('UTP_temporal.csv')
w1,w2,w3,stress,w4=[js(n+'_analysis.json') for n in ['W1','W2','W3','Stress','W4']]
# Verify all six t intervals from the seed contrasts, and reconcile the cells and counts.
for r in contr.itertuples():
 x=seeds.loc[seeds.network==r.network,r.contrast].to_numpy(); assert len(x)==128 and len(set(seeds.loc[seeds.network==r.network,'seed_index']))==128
 h=stats.t.ppf((1+r.confidence_level)/2,127)*x.std(ddof=1)/np.sqrt(128)
 np.testing.assert_allclose([x.mean(),x.mean()-h,x.mean()+h],[r.estimate,r.lower,r.upper],rtol=0,atol=1e-11)
 assert (int((x>1e-12).sum()),int((x< -1e-12).sum()),int((abs(x)<=1e-12).sum()))==(r.positive,r.negative,r.zero)
for net in ['UTP','UM']:
 a=cell[cell.network==net].set_index('cell'); b=contr[contr.network==net].set_index('contrast'); y=a.mean_unserved_per_100
 np.testing.assert_allclose(y,100*a.unserved_requests/a.request_instances,atol=1e-11)
 np.testing.assert_allclose([y.A_balanced-y.A,y.A_balanced_unequal_fleet-y.A_proportional,(y.A_balanced_unequal_fleet-y.A_proportional)-(y.A_balanced-y.A)],b.loc[['equal_fleet','unequal_fleet','interaction'],'estimate'],atol=1e-11)
 c=cohorts[cohorts.network==net]; o=op[op.network==net].iloc[0]; assert c.requests.sum()==o.requests==a.request_instances.sum()==460800 and c.unserved.sum()==o.unserved==a.unserved_requests.sum()
 np.testing.assert_allclose(c.unserved_pct,100*c.unserved/c.requests,atol=1e-11)
 assert (cover[cover.network==net].actual_pct<=100+1e-9).all()
 assert len(strata[strata.network==net])==6
 assert (strata[strata.network==net].equal_fleet<0).all() and (strata[strata.network==net].unequal_fleet>0).all()
# Compare W2 exact frozen values, W4 from frozen report keys checked below by recursive path.
for key,c in [('port_at_equal_fleet','equal_fleet'),('port_at_unequal_fleet','unequal_fleet')]:
 r=contr[(contr.network=='UTP')&(contr.contrast==c)].iloc[0]; q=w2['intervals']['service_secondary'][key]; np.testing.assert_allclose([r.estimate,r.lower,r.upper],[q['mean'],q['lower'],q['upper']],atol=1e-11)
# style: readable at 7.16-inch double-column width, vector text in PDF/SVG
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.titlesize':10,'axes.labelsize':9,'xtick.labelsize':8,'ytick.labelsize':8,'legend.fontsize':8,'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':0.7,'xtick.major.width':0.7,'ytick.major.width':0.7,'savefig.facecolor':'white','figure.facecolor':'white','axes.unicode_minus':True})
BLUE='#0072B2'; ORANGE='#D55E00'; GRAY='#5B6570'; INK='#202830'; PALE='#DCE4EA'; NET={'UTP':BLUE,'UM':ORANGE}; figs=[]
def save(fig,name):
 for ext in ['pdf','svg','png']:
  fig.savefig(F/(name+'.'+ext),dpi=600 if ext=='png' else 150)
 figs.append((name,fig))
def grid(ax,axis='y'):
 ax.grid(axis=axis,color='#e1e5e8',linewidth=.5); ax.set_axisbelow(True)
# Fig 1: 2x2 exact design, using vectors rather than misleading pictograms.
fig,ax=plt.subplots(figsize=(7.16,3.35));ax.set_xlim(0,10);ax.set_ylim(0,6.2);ax.axis('off')
ax.text(4.1,5.82,'Uneven ports (1 / 2 / 3)',ha='center',weight='bold');ax.text(7.95,5.82,'Balanced ports (2 / 2 / 2)',ha='center',weight='bold')
ax.text(.06,4.18,'Even fleet\n4 / 4 / 4',ha='left',va='center',weight='bold');ax.text(.06,1.82,'Uneven fleet\n2 / 4 / 6',ha='left',va='center',weight='bold')
for i,(fleet,labels) in enumerate([([4,4,4],['A','A_balanced']),([2,4,6],['A_proportional','A_balanced_unequal_fleet'])]):
 for j,ports in enumerate(([1,2,3],[2,2,2])):
  xx=2.24+j*3.85; yy=3.1-i*2.35
  ax.add_patch(Rectangle((xx,yy),3.65,2.12,facecolor='#f7f9fa',edgecolor='#acb8c0',lw=.7))
  label=['Even / uneven','Even / balanced','Aligned','Uneven / balanced'][i*2+j]
  ax.text(xx+1.825,yy+1.83,label,ha='center',weight='bold',fontsize=9)
  for k,(n,p) in enumerate(zip(fleet,ports)):
   cx=xx+.61+k*1.20
   ax.text(cx,yy+1.39,['Low','Middle','High'][k],ha='center',fontsize=8)
   for l in range(n):ax.add_patch(Circle((cx-.29+(l%3)*.29,yy+.98-(l//3)*.25),.086,fc=BLUE,ec='none'))
   for l in range(p):ax.add_patch(Rectangle((cx-(p-1)*.13-.075+l*.26,yy+.24),.15,.18,fc=ORANGE,ec='none'))
ax.text(2.35,.23,'● Vehicle',color=BLUE,fontsize=9);ax.text(4.3,.23,'■ Charging port',color=ORANGE,fontsize=9);ax.text(9.83,.23,'12 vehicles / 6 ports',ha='right',fontsize=8,color=GRAY)
fig.subplots_adjust(left=.025,right=.985,top=.97,bottom=.04);save(fig,'Fig01_design')
# Fig 2: actual archived edge geometry, graph-node rather than representative feature coordinates.
fig,axes=plt.subplots(1,2,figsize=(7.16,3.85));fig.subplots_adjust(left=.04,right=.98,top=.87,bottom=.19,wspace=.13)
roles={'UTP':['P02','P08','P16'],'UM':['P05','P02','P01']}; graph_checks={}
for ax,net in zip(axes,['UTP','UM']):
 g=nx.read_graphml(S/(net+'.graphml'),force_multigraph=True); h=read(net+'_nominal.csv');h['demand_weight']=pd.to_numeric(h.demand_weight,errors='coerce'); h=h[h.demand_weight>0]; weight=h.groupby('node').demand_weight.sum(); assert len(weight)==(73 if net=='UTP' else 179)
 assert (g.number_of_nodes(),g.number_of_edges())==((474,1237) if net=='UTP' else (331,717))
 trans=Transformer.from_crs('EPSG:4326','EPSG:32647',always_xy=True); coords={str(n):trans.transform(float(d['x']),float(d['y'])) for n,d in g.nodes(data=True)}
 seg=[]
 for u,v,d in g.edges(data=True):
  if 'geometry' in d:
   geom=wkt.loads(d['geometry']);lines=[geom] if geom.geom_type=='LineString' else list(geom.geoms)
   for line in lines:
    xx,yy=trans.transform(*np.asarray(line.coords).T[:2]);seg.append(np.column_stack([xx,yy]))
  else:seg.append([coords[u],coords[v]])
 ax.add_collection(LineCollection(seg,colors='#8a949b',lw=.55,alpha=.85,zorder=1)); ax.autoscale();ax.set_aspect('equal'); ax.margins(.08)
 pts=np.array([coords[str(int(n))] for n in weight.index]);share=weight.to_numpy()/weight.sum(); ax.scatter(*pts.T,s=1700*share,facecolor=BLUE,alpha=.64,edgecolor='white',linewidth=.25,zorder=2)
 if net=='UTP': dep=js('UTP_export_report.json')['graph']['depot_nodes']
 else:
  # Depot IDs and node IDs are verified in the static export.
  d=read('UM_static_depot_access.csv'); dep={}
  for p in roles[net]:
   sub=d[d['role'].astype(str).str.endswith(':'+p)]
   assert len(sub)==179 and sub.depot_node.nunique()==1
   dep[p]=int(sub['depot_node'].iloc[0])
 for k,p in enumerate(roles[net]):
  x,y=coords[str(dep[p])];ax.scatter(x,y,s=65,marker='s',c=ORANGE,edgecolor='white',linewidth=.8,zorder=4);ax.annotate(f'{p} ({["L","M","H"][k]})',(x,y),xytext=(5,5 if k!=1 else -10),textcoords='offset points',fontsize=8,weight='bold',color=INK,zorder=5,bbox=dict(fc='white',ec='none',alpha=.8,pad=.65))
 x0,x1=ax.get_xlim(); y0,y1=ax.get_ylim(); sx=x0+.06*(x1-x0);sy=y0+.06*(y1-y0); length=500;ax.plot([sx,sx+length],[sy,sy],c=INK,lw=1.8);ax.text(sx+length/2,sy+.025*(y1-y0),'500 m',ha='center',fontsize=7);ax.annotate('N',xy=(x1-.07*(x1-x0),y1-.04*(y1-y0)),xytext=(x1-.07*(x1-x0),y1-.17*(y1-y0)),ha='center',arrowprops=dict(arrowstyle='-|>',lw=.8),fontsize=8)
 ax.set_title(f'({"a" if net=="UTP" else "b"}) {net} — {"undirected runtime" if net=="UTP" else "directed runtime"}');ax.set_xticks([]);ax.set_yticks([]); [sp.set_visible(False) for sp in ax.spines.values()]; graph_checks[net]={'nodes':g.number_of_nodes(),'edges':g.number_of_edges(),'positive_nodes':len(weight),'weight_sum':float(weight.sum()),'depot_nodes':dep}
fig.legend(handles=[Line2D([0],[0],color='#8a949b',lw=1,label='Archived road geometry'),Line2D([0],[0],marker='o',linestyle='',color=BLUE,label='Nominal weight (area ∝ share)'),Line2D([0],[0],marker='s',linestyle='',color=ORANGE,label='Active depot (L/M/H)')],loc='lower center',bbox_to_anchor=(.5,.068),ncol=3,frameon=False,fontsize=7.5)
fig.text(.5,.027,'© OpenStreetMap contributors • openstreetmap.org/copyright • private review; UTP lineage pending',ha='center',fontsize=6.7,color=GRAY);save(fig,'Fig02_networks')
# Fig 3: frozen contrasts with explicit intervals and natural unit estimates.
fig,ax=plt.subplots(figsize=(7.16,3.25));fig.subplots_adjust(left=.27,right=.97,bottom=.20,top=.92); ax.axvline(0,c=GRAY,lw=.8,ls='--')
for i,r in enumerate(contr.itertuples()):
 y=5-i+(0.25 if i<3 else -.15);c=NET[r.network]
 ax.errorbar(r.estimate,y,xerr=[[r.estimate-r.lower],[r.upper-r.estimate]],fmt='o' if r.network=='UTP' else 's',c=c,capsize=3,ms=5,lw=1.35)
 ax.text(1.53,y,f'{r.estimate:+.3f}  [{r.lower:.3f}, {r.upper:.3f}]',va='center',fontsize=7.7)
ax.set_yticks([5.25,4.25,3.25,1.85,.85,-.15],['UTP: equal (98.75%)','UTP: unequal (98.75%)','UTP: interaction (95%)','UM: equal (97.5%)','UM: unequal (97.5%)','UM: interaction (95%)']);ax.set_xlim(-1.12,2.79);ax.set_xticks([-1,-.5,0,.5,1,1.5]);ax.set_ylim(-.65,5.75);ax.set_xlabel('Effect (unserved requests per 100)');grid(ax,'x');ax.spines['left'].set_visible(False);ax.tick_params(axis='y',length=0);ax.axhline(2.55,c=PALE,lw=.6);save(fig,'Fig03_frozen_contrasts')
# Fig 4: cell means, shared y-range width but different baselines, not comparative severity plot.
fig,axes=plt.subplots(1,2,figsize=(7.16,3.10),sharex=True);fig.subplots_adjust(left=.11,right=.98,top=.78,bottom=.25,wspace=.31)
for ax,net in zip(axes,['UTP','UM']):
 y=cell[cell.network==net].set_index('cell').mean_unserved_per_100
 for lab,ids,c,m in [('Even fleet',['A','A_balanced'],BLUE,'o'),('Uneven fleet',['A_proportional','A_balanced_unequal_fleet'],ORANGE,'s')]:
  v=y.loc[ids].to_numpy();ax.plot([0,1],v,marker=m,ms=5,c=c,lw=1.5,label=lab)
  for j,z in enumerate(v):
   above = (lab=='Even fleet') if j==0 or net=='UTP' else (lab=='Uneven fleet')
   ax.annotate(f'{z:.2f}',(j,z),xytext=(0,8 if above else -13),textcoords='offset points',ha='center',fontsize=8,c=c)
 ax.set_xlim(-.22,1.22); ax.set_ylim((16.45,18.25) if net=='UTP' else (48.85,50.65));ax.set_title(net+' (local y-axis)');ax.set_xticks([0,1],['1 / 2 / 3','2 / 2 / 2']);ax.set_xlabel('Charging ports');grid(ax)
axes[0].set_ylabel('Mean unserved per 100');fig.legend(*axes[0].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.5,.98),ncol=2,frameon=False);fig.text(.5,.035,'Descriptive means; equal axis spans, different baselines.',ha='center',fontsize=8,color=GRAY);save(fig,'Fig04_cell_means')
# Fig 5: arrival cohorts, denominator-defined descriptive proportions.
fig,ax=plt.subplots(figsize=(3.54,2.78));fig.subplots_adjust(left=.20,right=.97,bottom=.24,top=.88)
for net,off in [('UTP',-.18),('UM',.18)]:
 q=cohorts[cohorts.network==net]; xx=np.arange(3)+off; bars=ax.bar(xx,q.unserved_pct,width=.34,color=NET[net],label=net)
 for b,v in zip(bars,q.unserved_pct):ax.text(b.get_x()+b.get_width()/2,v+2,f'{v:.1f}',ha='center',fontsize=7.4)
ax.set_ylim(0,100);ax.set_yticks([0,20,40,60,80,100]);ax.set_ylabel('Unserved arrivals (%)');ax.set_xticks(range(3),['0–10','10–20','20–30']);ax.set_xlabel('Arrival cohort (min)');grid(ax);ax.legend(loc='upper left',ncol=2,frameon=False);save(fig,'Fig05_arrival_cohorts')
# Supplemental figure S1: time-resolved retrospective UTP interaction.
fig,ax=plt.subplots(figsize=(3.54,2.75));fig.subplots_adjust(left=.20,right=.97,top=.91,bottom=.21)
temporal=temporal[pd.to_numeric(temporal.time_s,errors='coerce').notna()].copy(); x=pd.to_numeric(temporal.time_s)/60; y=temporal.interaction_mean_per_100;ax.axhline(0,c=GRAY,lw=.8);ax.axvline(30,c=GRAY,ls='--',lw=.8);ax.fill_between(x,temporal.interaction_ci_lower,temporal.interaction_ci_upper,color=BLUE,alpha=.17);ax.plot(x,y,c=BLUE,marker='o',ms=3,lw=1.4);ax.set_xlabel('Elapsed episode time (min)');ax.set_ylabel('Interaction (unserved per 100)');grid(ax);ax.text(29.3,ax.get_ylim()[1]*.92,'Release ends',ha='right',fontsize=7,color=GRAY);save(fig,'FigS01_UTP_timing')
# Supplemental S2: static coverage by role and scenario, actual-instance weights distinct from node count.
fig,axes=plt.subplots(1,2,figsize=(7.16,2.90),sharey=True);fig.subplots_adjust(left=.11,right=.98,bottom=.23,top=.75,wspace=.12)
for ax,net in zip(axes,['UTP','UM']):
 for i,(sc,col,mark) in enumerate(zip(['nominal','academic','hostel'],[BLUE,ORANGE,'#009E73'],['o','s','^'])):
  q=cover[(cover.network==net)&(cover.scenario==sc)].set_index('role').loc[roles[net] if net=='UTP' else ['UM:'+v for v in roles[net]]];ax.scatter(np.arange(3)+(i-1)*.13,q.actual_pct,s=28,c=col,marker=mark,label=sc,zorder=3)
 ax.set_xticks(range(3),['Low','Middle','High']);ax.set_ylim(65,104);ax.set_title(net);ax.set_xlabel('Depot role');grid(ax)
axes[0].set_ylabel('Realized pickup instances\nwithin static reference (%)');fig.legend(*axes[0].get_legend_handles_labels(),ncol=3,loc='upper center',bbox_to_anchor=(.5,.98),frameon=False);save(fig,'FigS02_depot_coverage')
# Tables: source CSVs preserve full precision; formatted Markdown companion.
notes={}; tablelist=[]
def tab(name,df,caption):
 df.to_csv(T/(name+'.csv'),index=False);notes[name]=caption;tablelist.append((name,df));return df
def recrow(c,k,q,unit='unserved per 100',status='frozen'):
 return {'campaign':c,'contrast':k,'n_seeds':q['n_seeds'],'estimate':q['mean'],'lower':q['lower'],'upper':q['upper'],'CI_pct':100*(1-.05/q['family_size']),'unit':unit,'status':status}
param=[('Vehicles','12','Fixed W2/W4 design'),('Charging ports / depots','6 / 3','Fixed budget'),('Fleet placements','4/4/4; 2/4/6','Low / middle / high depot roles'),('Port allocations','1/2/3; 2/2/2','Fixed vectors'),('Demand','150 in 1800 s','Proxy scenarios; W1 also 100'),('Pickup deadline','480 s','Maximum pickup wait'),('Episode cap','14400 s','Termination also by completion/settling'),('Dispatch','Greedy; Hungarian','Fixed conditions, equal weights'),('Initial SOC / reserve','25% / 20%','450 Wh initially above reserve'),('Battery capacity','9000 Wh','Model assumption'),('Speed cap / motion step','22 km/h / 0.30 s','Model assumption'),('Boarding dwell','10 s','Model assumption'),('E0 travel/dwell and parked auxiliary','50 W / 50 W','Model assumption'),('E1/E3 active auxiliary','292.8 W','50 W + Brown et al. (2022) 242.8 W analogue'),('E0/E1 charger DC bus','1500 W','Model assumption'),('E2/E3 charger DC bus','1130 W','Rentech datasheet analogue'),('Charger / battery charge efficiency','0.90 / 0.85','Model assumption'),('Charge taper onset / end fraction','0.80 SOC / 0.10','Model assumption'),('Low-energy restart margin','50 Wh','Model assumption')]
tab('Table01_parameters',pd.DataFrame(param,columns=['Parameter','Value','Source_or_scope']),'W2/W4 shared operating point (E0), and W1 energy sensitivity inputs. Not field calibrated; see source provenance.')
inv=js('campaign_inventory.json'); seedsn={'W1':64,'W2':128,'W3':128,'Stress':128}; rr=[{'campaign':r['campaign'],'network':'UTP','fresh_inferential':r['fresh'],'pilot':0,'original_replay':r['replay'],'seed_blocks':seedsn[r['campaign']]} for r in inv['historical_campaigns']];rr.append({'campaign':'W4','network':'UM','fresh_inferential':3072,'pilot':96,'original_replay':0,'seed_blocks':128});assert sum(r['fresh_inferential'] for r in rr)==22272
tab('Table02_campaign_inventory',pd.DataFrame(rr),'Fresh inferential runs are separate from 84 original replay receipts, 96 W4 pilot jobs, technical fixtures and 24 later numerical verification replays. Across-campaign counts do not represent one inferential sample.')
main=contr.copy(); main['CI_pct']=100*main.confidence_level;main['requests_per_150_episode']=1.5*main.estimate;main['episode_CI_lower']=1.5*main.lower;main['episode_CI_upper']=1.5*main.upper;main['status']='frozen';tab('Table03_main_contrasts',main[['network','contrast','n','estimate','lower','upper','CI_pct','requests_per_150_episode','episode_CI_lower','episode_CI_upper','status']],'Frozen paired-t effects in unserved requests per 100; episode conversion multiplies by 1.5. Interaction is a difference of balancing effects, not savings. Separate 95% primary and adjusted secondary families.')
rows=[]
for k in ['dA(E3,150)']:rows.append(recrow('W1',k,w1['intervals']['primary'][k]))
for k in ['dA(E0,150)','dA(E1,150)','dA(E2,150)']:rows.append(recrow('W1',k,w1['intervals']['energy_sensitivity'][k]))
for k in ['dA(E0,100)','dA(E3,100)']:rows.append(recrow('W1',k,w1['intervals']['operating_point'][k]))
rows.append(recrow('Stress','A_balanced-A',stress['secondary_service']['A_balanced-A']))
rows.append(recrow('W3','port_at_FIFO',w3['intervals']['service_secondary']['port_at_FIFO']))
rows.append(recrow('W3','port_at_low_SOC',w3['intervals']['service_secondary']['port_at_low_SOC']))
rows.append(recrow('W3','port × charging priority interaction',w3['intervals']['primary']['interaction']))
for k in ['policy_at_unequal_ports','policy_at_balanced_ports']:rows.append(recrow('W3',k,w3['intervals']['service_secondary'][k]))
tab('Table04_supporting_frozen_results',pd.DataFrame(rows),'Selected supporting contrasts from the original frozen families. W1 dA denotes balanced minus uneven ports at the tested equal fleet; E0–E3 energy definitions in Table I. W3 primary is the port-by-policy interaction, not the direct policy difference. No equivalence claim. Stress equal-fleet contrast is not the stress primary B−A.')
tab('Table05_operating_metrics',op,'Descriptive episode metrics. Pooled throughput is total completions / total elapsed fleet-hours; mean episode throughput is the mean of episode-specific ratios. Neither is steady state or directly comparable to the arrival-window release rate.')
tab('TableS01_cell_means',cell,'Four tested layouts only; lowest observed mean is aligned in both networks, not a global optimum.')
tab('TableS02_arrival_cohorts',cohorts,'Retrospective descriptive counts and rates; denominator is requests within the respective arrival cohort across repeated matched layouts.')
tab('TableS03_depot_coverage',cover,'Static depot-to-pickup reference (480 s) under each runtime routing representation; node, proxy weight and realized-instance coverage are distinct. Not dynamic service feasibility.')
srows=[]
for k,v in w2['intervals']['operational'].items():
 if k.startswith('shutdown_fleet_time_percent:'):
  row=recrow('W2 (UTP)',k.split(':')[1],v,'percentage points');srows.append(row)
for r in read('UM_shutdown.csv').itertuples():
 if r.endpoint=='shutdown_share_vehicle_time':srows.append(dict(campaign='W4 (UM)',contrast={'equal':'port_at_equal_fleet','unequal':'port_at_unequal_fleet','interaction':'interaction'}[r.contrast],n_seeds=r.n,estimate=r.mean,lower=r.lower,upper=r.upper,CI_pct=100*r.confidence_level,unit='percentage points',status='exploratory nominal'))
tab('TableS04_shutdown',pd.DataFrame(srows),'UTP operational family of six; UM retrospective nominal 95% intervals. The UM equal-fleet interval includes zero. No study-wide multiplicity guarantee.')
tab('TableS05_robustness',m8,'Exploratory M8 bootstrap (20,000 draws), sign-flip (20,000, plus-one correction) and Wilcoxon. Fixed RNG 20261207; sign tolerance 1e-12. Frozen paired-t results remain primary; tests rely on their assumptions.')
tab('TableS06_strata',strata,'Descriptive results by fixed scenario and dispatcher; not separately tested hypotheses.')
# Frozen W4 results and cells are compared directly as well as via the seed recomputation.
for label,key in [('equal_fleet','secondary_equal_fleet_balancing'),('unequal_fleet','secondary_unequal_fleet_balancing'),('interaction','primary_interaction')]:
 r=contr[(contr.network=='UM')&(contr.contrast==label)].iloc[0]; q=w4[key];np.testing.assert_allclose([r.estimate,r.lower,r.upper,r.confidence_level],[q['estimate'],q['lower'],q['upper'],q['confidence_level']],atol=1e-11)
for r in cell[cell.network=='UM'].itertuples():assert abs(r.mean_unserved_per_100-w4['absolute_cell_means'][r.cell])<1e-11
r=contr[(contr.network=='UTP')&(contr.contrast=='interaction')].iloc[0];q=w2['intervals']['primary']['interaction'];np.testing.assert_allclose([r.estimate,r.lower,r.upper],[q['mean'],q['lower'],q['upper']],atol=1e-11)
# Text versions are ready for editing; raw numerical CSVs are authoritative.
def fmt(x):
 if isinstance(x,(float,np.floating)):return f'{x:.5g}'
 return str(x).replace('|','\\|')
md=['# R23 — Manuscript tables (review draft)','Full precision in CSV. Main and supplementary numbering provisional.']
for name,df in tablelist:
 md+=['','## '+name,notes[name],'','| '+' | '.join(df.columns)+' |','| '+' | '.join(['---']*len(df.columns))+' |']
 md+=['| '+' | '.join(fmt(x) for x in row)+' |' for row in df.itertuples(index=False,name=None)]
(ROOT/'TABLES.md').write_text('\n'.join(md)+'\n');(ROOT/'TABLE_NOTES.json').write_text(json.dumps(notes,indent=2)+'\n')
# Review atlas: individual figures remain separate high-resolution and vector assets.
with PdfPages(ROOT/'FIGURE_ATLAS.pdf') as pdf:
 for name,fig in figs:pdf.savefig(fig)
for _,fig in figs:plt.close(fig)
report={'status':'R23_SOURCE_AND_ASSET_BUILD_PASS','source_files_verified':len(reg['source_files']),'source_manifest_entries_verified_at_collection':sum(reg['manifest_entries_checked'].values()),'frozen_intervals_recomputed':6,'absolute_means_and_counts_reconciled':8,'descriptive_strata_checked':12,'figures':len(figs),'tables':len(tablelist),'graph_checks':graph_checks,'new_simulations':0,'public_release_authorised':False,'scope':'Frozen/export-level verification and figure generation; no raw archive rerouting, new literature or licence clearance.'}
(ROOT/'verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
