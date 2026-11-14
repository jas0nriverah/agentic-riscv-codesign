"""Plot frozen fresh validation without mixing development panels."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE=Path(__file__).resolve().parent;OUT=HERE/'chained-add-validation'
p=json.loads((OUT/'audit.json').read_text())
labels=['All 16','No shift','Shift 5','Shift 13','Shift 21']
rows=[p]+list(p['groups'].values())
a=[r['reference']['metrics']['mae'] for r in rows];b=[r['candidate']['metrics']['mae'] for r in rows]
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'svg.fonttype':'none'})
fig,ax=plt.subplots(figsize=(9,4.7),layout='constrained')
x=list(range(5))
ax.bar([i-.18 for i in x],a,.36,color='#64748b',label='Original routed experts')
ax.bar([i+.18 for i in x],b,.36,color='#0f766e',label='Targeted addition expert')
ax.set_xticks(x,labels);ax.set_ylabel('Mean absolute error · packed cells')
ax.set_ylim(0,18);ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',alpha=.18);ax.set_axisbelow(True)
ax.legend(frameon=False,loc='upper right');ax.set_title('Fresh chained-addition validation',loc='left',fontweight='bold',pad=18)
for i,(u,v) in enumerate(zip(a,b)):
 ax.text(i-.18,u+.25,f'{u:.2f}',ha='center',fontsize=9);ax.text(i+.18,v+.25,f'{v:.2f}',ha='center',fontsize=9)
fig.supxlabel('16 reserved circuits · 4 per subgroup · 0 fits during validation\nCap64 false acceptances: 2 → 0; no abstentions. Synthetic transfer, not application-wide validation.',fontsize=9)
fig.savefig(OUT/'comparison.svg');fig.savefig(OUT/'comparison.png',dpi=180)
