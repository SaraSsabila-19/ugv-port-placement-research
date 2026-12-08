"""Generate editable vector and 300 dpi raster figures from R19 tables."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parent;O=P/'results';F=P/'figures';F.mkdir(exist_ok=True)
def read(n):
    with (O/n).open(newline='') as f:return list(csv.DictReader(f))
plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','figure.dpi':150})
colors={'UTP':'#2166ac','UM':'#b35806'}
def save(fig,n):
    fig.savefig(F/(n+'.svg'),bbox_inches='tight');fig.savefig(F/(n+'.png'),dpi=300,bbox_inches='tight');plt.close(fig)
rows=read('cross_network_contrasts.csv');fig,ax=plt.subplots(figsize=(6.9,3.35));ax.axvline(0,color='0.45',linestyle='--',linewidth=.8)
labels={'equal_fleet':'Equal fleet: balancing','unequal_fleet':'Unequal fleet: balancing','interaction':'Placement × port interaction'}
for k,contrast in enumerate(labels):
    for net,dy in [('UTP',.14),('UM',-.14)]:
        x=next(x for x in rows if x['network']==net and x['contrast']==contrast);m,l,u=[float(x[q]) for q in ['estimate','lower','upper']];ax.errorbar(m,2-k+dy,xerr=[[m-l],[u-m]],fmt='o',color=colors[net],capsize=3,markersize=5,label=net if k==0 else None)
ax.set_yticks([2,1,0],list(labels.values()));ax.set_ylim(-.48,2.48);ax.set_xlim(-1.05,1.55);ax.set_xlabel('Effect on unserved requests per 100');ax.legend(frameon=False,loc='lower left',bbox_to_anchor=(0,-.36),ncol=2);ax.grid(axis='x',alpha=.18);fig.subplots_adjust(left=.34,bottom=.28,right=.98,top=.96);save(fig,'fig1_cross_network_effects')
rows=read('absolute_cell_means.csv');fig,axs=plt.subplots(1,2,figsize=(6.9,3.25),sharey=False)
for ax,net in zip(axs,['UTP','UM']):
    m={x['cell']:float(x['mean_unserved_per_100']) for x in rows if x['network']==net}
    for ks,c,marker,label in [(('A','A_balanced'),'#2166ac','o','Equal fleet (4/4/4)'),(('A_proportional','A_balanced_unequal_fleet'),'#b35806','s','Unequal fleet (2/4/6)')]:
        ax.plot([0,1],[m[k] for k in ks],color=c,marker=marker,label=label,linewidth=1.6)
    ax.set_xticks([0,1],['1/2/3','2/2/2']);ax.set_xlim(-.14,1.14);ax.set_title(net);ax.set_xlabel('Ports by depot role');ax.grid(axis='y',alpha=.18)
axs[0].set_ylabel('Unserved requests per 100');fig.legend(*axs[0].get_legend_handles_labels(),loc='lower center',ncol=2,frameon=False);fig.subplots_adjust(bottom=.29,wspace=.37,left=.13,right=.98,top=.88);save(fig,'fig2_cell_means')
