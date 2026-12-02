"""Rebuild vector and 1000-dpi raster figures from restored canonical archives.
Usage: python build_figures.py RESTORED_ROOT PHASE5B_ROOT OUTPUT_DIR
No synthetic measured curves; Figure 1 is explicitly a construction.
"""
import csv,json,sys,collections
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
R,B,O=map(Path,sys.argv[1:]); O.mkdir(parents=True,exist_ok=True)
plt.rcParams.update({'font.size':10,'font.family':'DejaVu Sans','axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','savefig.facecolor':'white'})
blue='#28577D'; gold='#C48A2D'; red='#9F4036'; grey='#73808C'; green='#357B69'
def read(p):
    with p.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def save(fig,n):
    fig.savefig(O/(n+'.svg'),bbox_inches='tight',pad_inches=.08)
    fig.savefig(O/(n+'.png'),dpi=1000,bbox_inches='tight',pad_inches=.08)
    plt.close(fig)
# Fig1 conceptual exact one-shock example, two policies, no empirical quantities
fig,ax=plt.subplots(figsize=(6.3,2.4));ax.axis('off');ax.set_xlim(0,1);ax.set_ylim(0,1)
for x,title,k in [(0.23,'Before: capacity 2',2),(0.76,'After: capacity 1',1)]:
    ax.text(x,.90,title,ha='center',weight='bold',color=blue)
    ax.text(x,.72,'Prepare before observation',ha='center',fontsize=9)
    if k==2:
        ax.text(x,.50,'{rule a, rule b}',ha='center',bbox=dict(boxstyle='round,pad=.4',fc='#E6EEF4',ec=blue))
        for dx,t in [(-.12,'a'),(.12,'b')]:
            ax.annotate('',(x+dx,.23),(x,.42),arrowprops={'arrowstyle':'->','color':grey});ax.text(x+dx,.16,t+' ✓',ha='center',color=green)
        ax.text(x,.02,'Common policy exists',ha='center',color=green,weight='bold',fontsize=9)
    else:
        for dx,t in [(-.12,'rule a'),(.12,'rule b')]:
            ax.text(x+dx,.50,'{'+t+'}',ha='center',bbox=dict(boxstyle='round,pad=.3',fc='#F7EFE3',ec=gold),fontsize=9)
            ax.annotate('',(x+dx,.23),(x+dx,.41),arrowprops={'arrowstyle':'->','color':grey});ax.text(x+dx,.16,t[-1]+' ✓',ha='center',color=green)
        ax.text(x,.31,'choose one',ha='center',fontsize=8)
        ax.text(x,.02,'No common policy',ha='center',color=red,weight='bold',fontsize=9)
ax.plot([.495,.495],[.02,.92],color='#C8CDD1',lw=.8);save(fig,'F1_quantifiers')
# Fig2 stratum distributions
A=read(R/'regression_atlas/results/atlas.csv'); S=read(R/'regression_atlas/results/sparse_atlas.csv')
fig,axs=plt.subplots(1,2,figsize=(6.3,2.85),sharey=False)
for ax,rows,title in zip(axs,[A,S],['(a) Broad mutations (144)','(b) Sparse stress (60)']):
    counts=collections.Counter(int(a['min_loss_order']) for a in rows); vals=[counts[i] for i in range(5)]; bars=ax.bar(range(5),vals,color=[grey,blue,gold,red,red]);ax.bar_label(bars,padding=2,fontsize=9);ax.set_xticks(range(5),['None','1','2','3','4']);ax.set_ylim(0,max(vals)*1.20);ax.set_title(title,fontsize=10);ax.set_xlabel('Minimum loss order');ax.set_ylabel('Modifications');ax.grid(axis='y',alpha=.15)
fig.tight_layout();save(fig,'F2_atlas')
# Fig3 selected native witnesses and SQLite fixture
nr=next(x for x in json.loads((R/'regression_atlas/results/native_results.json').read_text()) if x['label']=='order4'); U=nr['loss_proof']['union']; tr=nr['trials']; g1=[[x for x in tr if x['stage']=='old' and x['u']==U],[x for x in tr if x['stage']=='new' and x['u']==U],[x for x in tr if x['stage']!='old' and x['u']!=U]]; ll=json.loads((B/'results/ledger_final/physical_trials.json').read_text()); su=json.loads((B/'results/ledger_final/supports.json').read_text()); g2=[[x for x in ll if x['group']==k] for k in ['maximal','active_positive','negative_control']]+[su]; print('figure groups',[(len(g),sum(x.get('recovered',x.get('restored',False)) for x in g)) for g in g1+g2]); fig,axs=plt.subplots(1,2,figsize=(6.3,2.85));
for ax,vals,tot,title in [(axs[0],[sum(x['recovered'] for x in g) for g in g1],[len(g) for g in g1],'(a) CAP-Lab order-four witness'),(axs[1],[sum(x['restored'] for x in g) for g in g2],[len(g) for g in g2],'(b) SQLite physical trials')]:
    x=np.arange(len(vals));ax.bar(x,vals,color=green,label='Successful');ax.bar(x,np.array(tot)-vals,bottom=vals,color=red,label='Failed');ax.set_xticks(x,(['Old\nfull','New\nfull','New\ntriples'] if len(x)==3 else ['Maximal\nfeasible','Active\npositive','Negative\ncontrols','Support\naudit']),fontsize=8);ax.set_title(title,fontsize=10);ax.set_ylabel('Trajectories');ax.legend(fontsize=8,frameon=False);ax.set_ylim(0,max(tot)*1.18);ax.grid(axis='y',alpha=.15)
fig.tight_layout();save(fig,'F3_native_recovery')
# Fig4 quotient complexity; observed exact union count from catalog closure
sc=read(R/'regression_atlas/results/context_scaling.csv'); ns=[];us=[]
for r in sc:
    reachable={0}
    for e in json.loads(r['envelopes']):reachable|={u|e for u in reachable}
    ns.append(int(r['contexts']));us.append(np.log2(len(reachable)))
fig,ax=plt.subplots(figsize=(6.3,2.55));ax.plot(ns,ns,marker='o',color=blue,label='All labelled families');ax.plot(ns,us,marker='s',color=green,label='Attainable fault unions');ax.set_xlabel('Context labels');ax.set_ylabel('log₂(number of sets)');ax.set_xticks(ns);ax.grid(alpha=.2);ax.legend(frameon=False,fontsize=9);ax.text(130,20,'d = 5; at most 32 unions',color=green,fontsize=9);fig.tight_layout();save(fig,'F4_quotient')
# Fig5 raw paired costs and cumulative counts
rows=read(B/'results/benchmark/timing.csv'); paired=json.loads((B/'results/paired_summary.json').read_text()); by=collections.defaultdict(dict)
for r in rows:by[(r['rep'],r['sequence'],r['step'])][r['method']]=int(r['total_ns'])/1e6
fig,axs=plt.subplots(1,2,figsize=(6.3,3.0));ax=axs[0];xx=[r['dp_cold'] for r in by.values()];yy=[r['boundary_cold'] for r in by.values()];lim=[min(xx+yy)*.85,max(xx+yy)*1.2];ax.scatter(xx,yy,s=14,alpha=.6,color=blue,edgecolors='none');ax.plot(lim,lim,color=grey,ls='--',lw=1);ax.set(xscale='log',yscale='log',xlim=lim,ylim=lim,xlabel='DP cold (ms)',ylabel='Boundary cold (ms)',title='(a) All 120 paired evaluations');ax.grid(alpha=.15)
ax=axs[1]
for method,ref,color,label,mark in [('boundary_cold','dp_cold',green,'Boundary / DP','o'),('boundary_incremental','boundary_cold',gold,'Incremental boundary / cold','s'),('dp_incremental','dp_cold',blue,'Incremental DP / cold','^')]:
    r=next(z for z in paired if z['method']==method and z['reference']==ref);ax.plot(range(1,6),r['cumulative_faster_through_step_1_to_5'],color=color,marker=mark,label=label)
ax.set(xlabel='Updates accumulated',ylabel='Sequence-repeats faster (of 24)',title='(b) Amortisation',xticks=range(1,6),ylim=(0,25));ax.grid(alpha=.15);ax.legend(fontsize=7.5,loc='lower right',frameon=False);fig.tight_layout();save(fig,'F5_verification')
# Fig6 data support matrix
fig,ax=plt.subplots(figsize=(6.3,2.75)); vals=np.zeros((5,4),dtype=int)
for trial in su: vals[trial['chosen'],trial['fault']]=int(trial['restored'])
from matplotlib.colors import ListedColormap
ax.imshow(vals,cmap=ListedColormap(['#F0E3DF','#DCECE4']),aspect='auto',vmin=0,vmax=1);ax.set_xticks(range(4),['D0','D1','D2','D3']);ax.set_yticks(range(5),['Event JSON','Audit CSV','SQLite copy','Checkpoint','Compound']);
for i in range(5):
    for j in range(4):ax.text(j,i,'Restored' if vals[i,j] else 'Failed',ha='center',va='center',fontsize=8,color=green if vals[i,j] else red)
ax.set_xlabel('Fault type');ax.set_title('Observed support: all 20 frozen combinations');fig.tight_layout();save(fig,'F6_sqlite_support')
