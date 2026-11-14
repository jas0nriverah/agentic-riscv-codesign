"""Recompute structural applicability; never infer accuracy from coverage."""
from hashlib import sha256
from shift_expert import applies


def audit(report):
    pool = report['pool']
    forms = [row['formula'] for row in pool]
    if len(set(forms)) != len(forms):
        raise ValueError('Duplicate application formulas')
    for row in pool:
        if type(row['normalized_new']) is not bool or type(row['eligible']) is not bool:
            raise ValueError('Invalid applicability flags')
        if row['eligible'] != applies(row['formula']):
            raise ValueError('Applicability differs from expert')
    novel = sorted([r['formula'] for r in pool if r['normalized_new']],
                   key=lambda f: sha256(f.encode()).hexdigest())
    selected = novel[:16]
    expected = dict(pool_count=len(forms), novel_count=len(novel),
                    eligible_pool_count=sum(applies(f) for f in forms),
                    eligible_novel_count=sum(applies(f) for f in novel),
                    eligible_selected_count=sum(applies(f) for f in selected))
    if report['selected'] != selected or any(report[k] != v for k,v in expected.items()):
        raise ValueError('Application coverage or selection mismatch')
    return dict(**expected, status='outside_expert_scope' if expected['eligible_pool_count']==0 else 'requires_accuracy_measurement',
                accuracy_measured=False,
                limitation='Recorded novelty flags are not a general semantic-independence proof; coverage is not accuracy.')
