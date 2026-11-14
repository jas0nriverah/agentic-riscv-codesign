"""Retrieval-grounded review of measured circuit-neighbor proposals at a Git cutoff."""
import argparse
import json
import re
from pathlib import PurePosixPath

from retrieve import Index, git

QUESTION = 'Should we promote the retrieval model matching multiply operands by width?'
CUTOFF = 'a6150371156e4f332bcb820d4dbfd3e3647675fd'


def review(question, revision=CUTOFF):
    index = Index(include_tables=True, revision=revision, include_agent=True)
    hits = index.search(question, 'hybrid', k=3)
    proposals = []
    # Expand only the top-ranked experiment section. A single table cell can
    # omit both the comparison endpoint and the linked structured receipts.
    context = []
    if hits and hits[0]['path'] == 'research/agent/README.md':
        best = hits[0]
        context = [p for p in index.passages if p['path'] == best['path']
                   and p['heading'] == best['heading']]
    for hit in context:
        for filename in re.findall(r'\]\(([\w-]+\.json)\)', hit['text']):
            path = str(PurePosixPath(hit['path']).parent / filename)
            record = json.loads(git('show', f'{index.revision}:{path}'))
            if 'panels' in record:
                for panel, data in record['panels'].items():
                    if not {'base', 'width', 'changed'} <= data.keys():
                        continue
                    comparisons = {key: [data['base'][key], data['width'][key]] for key in data['base']}
                    regressions = [key for key, (before, after) in comparisons.items() if after > before]
                    proposals.append(dict(section=hit['heading'], passage_line=hit['line'], source=path,
                                          report=hit['path'], scope=panel, comparisons=comparisons,
                                          regressions=regressions, changed_rows=len(data['changed']),
                                          decision='reject' if regressions else 'requires_fresh_validation'))
                continue
            if not {'baseline', 'retrieval', 'scope', 'groups'} <= record.keys():
                continue
            comparisons = {}
            for metric in ('group_macro_mae', 'positive_mape', 'worst_underestimate'):
                comparisons[metric] = [record[model][metric] for model in ('baseline', 'retrieval')]
            regressions = [key for key, (before, after) in comparisons.items() if after > before]
            changed = record.get('changed_rows')
            if changed is None:
                changed = record['improved_cases'] + record['worsened_cases'] if 'improved_cases' in record else None
                # Equal absolute error can hide a changed point. Only zero eligible rows proves inactivity.
                if record.get('eligible_rows') != 0:
                    changed = None
            proposals.append(dict(section=hit['heading'], passage_line=hit['line'], source=path,
                                  report=hit['path'], scope=record['scope'], comparisons=comparisons,
                                  regressions=regressions, changed_rows=changed,
                                  decision='reject' if regressions or changed == 0 else 'requires_fresh_validation'))
    return dict(question=question, revision=index.revision, retrieved=hits,
                overall_decision=('insufficient_evidence' if not proposals else
                                  'reject' if any(p['decision']=='reject' for p in proposals)
                                  else 'requires_fresh_validation'),
                status='candidate_evidence_found' if proposals else 'insufficient_candidate_evidence',
                reviews=proposals)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('question', nargs='?', default=QUESTION)
    parser.add_argument('--revision', default=CUTOFF)
    args = parser.parse_args()
    print(json.dumps(review(args.question, args.revision), indent=2))
