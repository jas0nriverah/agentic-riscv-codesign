"""Recompute latest failed model comparisons at a pinned repository revision."""
import json
import subprocess
from retrieve import git,ROOT
from prelut_learned_router import score
CUTOFF='cdb35054'

def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip()
    def read(path):return json.loads(subprocess.check_output(['git','show',f'{revision}:research/agent/{path}'],cwd=ROOT))
    baseline=read('residual-resolution/outcome.json');evidence=[];experiments={}
    for name in ('addition-bit-trial','seed-ensemble-audit','mapped-decomposition-trial'):
        saved=read(name+'/outcome.json');count=0
        for panel,r in saved['results'].items():
            ys=read(panel+'/outcome.json')['packed_labels'];reference=baseline['results'][panel]['responses']['candidate']
            candidate=r['responses'] if name=='seed-ensemble-audit' else r['responses']['candidate']
            if len(candidate)!=len(ys) or [x['status'] for x in candidate]!=[x['status'] for x in reference]:raise ValueError('Coverage mismatch')
            for group,g in baseline['results'][panel]['comparisons'].items():
                idx=g['indices'];a=score([reference[i] for i in idx],[ys[i] for i in idx]);b=score([candidate[i] for i in idx],[ys[i] for i in idx])
                recorded=r['comparisons' if name=='addition-bit-trial' else 'groups'][group]
                if a!=recorded['reference'] or b!=recorded['candidate']:raise ValueError('Stored score mismatch')
                for metric,value in a['metrics'].items():
                    regression=b['metrics'][metric]>value+1e-12;count+=int(regression)
                    evidence.append(dict(id=f'M{len(evidence)+1}',experiment=name,panel=panel,group=group,metric=metric,incumbent=value,candidate=b['metrics'][metric],regression=regression,denominator=len(idx),generalization_scope='consumed_development_only',source=f'research/agent/{name}/outcome.json'))
        experiments[name]=dict(regression_count=count,eligible_for_promotion=False)
    paired=read('paired-feature-seeds/outcome.json');repeat=[]
    for seed,arms in paired['results'].items():
        panel='commuted-add-boundary';ys=read(panel+'/outcome.json')['packed_labels']
        values={arm:score(r[panel]['responses'],ys)['metrics']['cap64_false_accept'] for arm,r in arms.items()}
        repeat.append(dict(seed=seed,**values))
        evidence.append(dict(id=f'M{len(evidence)+1}',experiment='paired-feature-seeds',panel=panel,group='pooled',metric='cap64_false_accept',incumbent=values['counts'],candidate=values['bits'],regression=values['bits']>values['counts'],denominator=len(ys),seed=seed,generalization_scope='consumed_development_only',source='research/agent/paired-feature-seeds/outcome.json'))
    return dict(candidate='model_followups',revision=revision,evidence=evidence,experiments=experiments,paired_boundary=repeat,regression_ids=[e['id'] for e in evidence if e['regression']],decision='reject_tested_followups',execution_allowed=False,
        interpretation='All three tested followups retain regressions. Bit descriptors introduce two boundary cap64 false acceptances in each paired seed. Keep current model. Do not select only improved panels or a favorable seed, infer independent validation, or treat a passing artifact test as passing a model gate.')
