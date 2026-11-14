"""Pinned, recomputed budget-policy evidence; no model promotion authority."""
from hashlib import sha256
import json
import subprocess
from retrieve import git,ROOT
from panel_margin_audit import margin,evaluate,CAPS
CUTOFF='fb024f9a'

def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip()
    def raw(path):return subprocess.check_output(['git','show',f'{revision}:research/agent/{path}'],cwd=ROOT)
    def read(path):return json.loads(raw(path))
    saved=read('panel-margin-audit/outcome.json')
    for path,digest in saved['source_sha256'].items():
        if sha256(raw(path)).hexdigest()!=digest:raise ValueError('Budget-policy source changed')
    panels={}
    for name,r in read('residual-resolution/outcome.json')['results'].items():
        ys=read(name+'/outcome.json')['packed_labels']
        seq=r['responses']['candidate']
        if len(seq)!=len(ys):raise ValueError('Prediction/label count mismatch')
        panels[name]=[(row['predicted_cells'],y) for row,y in zip(seq,ys,strict=True)]
    totals={arm:{key:0 for key in ('accept','reject','unresolved','false_accept','false_reject')} for arm in ('point','buffered')}
    for name,rows in panels.items():
        q=margin(panels,name)
        if q!=saved['results'][name]['margin']:raise ValueError('Margin mismatch')
        for cap in CAPS:
            for arm,buffer in [('point',0),('buffered',q)]:
                result=evaluate(rows,cap,buffer)
                if result!=saved['results'][name]['caps'][str(cap)][arm]:raise ValueError('Policy replay mismatch')
                for key,value in result.items():totals[arm][key]+=value
    if totals!=saved['totals']:raise ValueError('Aggregate mismatch')
    denominator=sum(len(rows) for rows in panels.values())*len(CAPS)
    evidence=[dict(id=f'B{i+1}',metric=key,incumbent=totals['point'][key],candidate=totals['buffered'][key],denominator=denominator,unit='circuit_cap_pairs',source='research/agent/panel-margin-audit/outcome.json',generalization_scope='consumed_development_only') for i,key in enumerate(totals['point'])]
    return dict(candidate='budget_policy',revision=revision,evidence=evidence,decision='requires_independent_validation',execution_allowed=False,model_accuracy_improved=False,calibrated_safety=False,
        distinct_circuits=sum(len(rows) for rows in panels.values()),caps=list(CAPS),measurements=0,fits=0,
        interpretation='Five observed false acceptances are deferred along with57 correct acceptances. False rejections remain11. This is an abstention tradeoff, not improved regression accuracy. Reused panels and selected caps preclude an independent safety claim.',
        related_sources=['research/agent/budget-consensus-audit/outcome.json','research/agent/semantic-collision-audit/outcome.json'])
