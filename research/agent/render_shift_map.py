"""Plot measured mapping costs; no prediction or generalization claim."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
HERE=Path(__file__).resolve().parent;OUT=HERE/'shift-offset-map'
r=json.loads((OUT/'outcome.json').read_text()); y=r['packed_labels'];x=list(range(32))
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'svg.fonttype':'none'})
fig,ax=plt.subplots(figsize=(10,4.7),layout='constrained')
ax.plot(x,y,color='#64748b',linewidth=1.2,zorder=1)
ax.scatter(x,y,color='#167d9a',s=30,label='Measured offset class',zorder=2)
high=[i for i in x if i%8==4];ax.scatter(high,[y[i] for i in high],color='#c65b1b',s=55,label='Offset ≡ 4 (mod 8)',zorder=3)
known=[2,21,24,31];ax.scatter(known,[y[i] for i in known],marker='s',facecolors='none',edgecolors='#111827',s=85,label='Previously fitted residue',zorder=4)
ax.set(xlabel='Effective shift-offset residue k (mod 32)',ylabel='Measured packed logic cells',xticks=range(0,32,2),ylim=(150,185),title='Variable-shift mapping cost depends on offset class')
ax.grid(axis='y',alpha=.2);ax.spines[['top','right']].set_visible(False)
ax.legend(loc='lower right',frameon=False,fontsize=9)
fig.supxlabel('sll(in0, addi(in1, k)) · iCE40 HX8K/CT256 · fixed pack-only flow\n32 measured classes of one expression shape; not independent validation.',fontsize=9)
for suffix in ('svg','pdf','png'):fig.savefig(OUT/f'mapping-cost.{suffix}',dpi=160)
