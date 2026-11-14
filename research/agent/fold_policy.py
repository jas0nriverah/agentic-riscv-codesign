"""Cross-fold policy-choice diagnostic from frozen paired decision transitions."""
import json
from fractions import Fraction
from retrieve import git, REVISION

CUTOFF = '40020dfe74752c27805a24124431cc149e5f8d1c'


def run():
    data = json.loads(git('show',f'{CUTOFF}:research/agent/acquisition-sensitivity.json'))
    rows = json.loads(git('show',f'{REVISION}:results/feature-comparison/predictions.json'))
    comparisons = []
    for cap in (32,64,128):
        deltas = [Fraction(0) for _ in range(5)]
        for seed, events in data['transitions'].items():
            seen = set()
            total = 0
            for event in events:
                if event['cap'] != cap or event['error_type'] != 'false_accept':
                    continue
                row = event['row']
                assert row not in seen and rows[row]['formula'] == event['formula']
                seen.add(row)
                assert event['actual'] == rows[row]['actual_lut4'] and event['actual'] > cap
                diff = int(event['diverse'] <= cap) - int(event['random'] <= cap)
                assert diff == (1 if event['transition']=='introduced' else -1)
                deltas[rows[row]['validation_fold']] += Fraction(diff,len(data['transitions']))
                total += diff
            assert total == data['metrics']['diverse']['caps'][str(cap)][0]-data['metrics'][seed]['caps'][str(cap)][0]
        for fold, observed in enumerate(deltas):
            evidence = sum(deltas)-observed
            # Negative means fewer false accepts under diversity. Ties retain random.
            choice = 'diverse' if evidence < 0 else 'random'
            realized = observed if choice=='diverse' else 0
            comparisons.append(dict(cap=cap,fold=fold,other_fold_delta=float(evidence),
                                    chosen=choice,withheld_delta=float(observed),
                                    chosen_minus_random=float(realized),
                                    regret_vs_fold_oracle=float(realized-min(0,observed))))
    return dict(evidence_revision=CUTOFF,rows=comparisons,summary={
        cap:{key:sum(r[key] for r in comparisons if r['cap']==cap)
             for key in ('withheld_delta','chosen_minus_random','regret_vs_fold_oracle')} for cap in (32,64,128)})


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
