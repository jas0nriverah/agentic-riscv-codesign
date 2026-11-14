"""Retrieval-grounded review of measured circuit-neighbor proposals at a Git cutoff."""
import argparse
import json
import re
from pathlib import PurePosixPath

from retrieve import Index, git

QUESTION = 'Should we promote the retrieval model matching multiply operands by width?'
CUTOFF = 'a6150371156e4f332bcb820d4dbfd3e3647675fd'


# File ownership is explicit because multiple candidates share report headings.
CANDIDATES = {
    'width': (('operand width', 'operands by width', 'matched width'), ('width-neighbors.json', 'width-transfer.json')),
    'size': (('size adjusted', 'cover normalization'), ('size-adjusted-neighbors.json',)),
    'topology': (('matched topology', 'same operator tree'), ('topology-neighbors.json',)),
    'raw': (('raw neighbor', 'raw retrieval'), ('circuit-neighbors.json',)),
}


def resolve(question):
    words = ' ' + ' '.join(re.findall(r'[a-z0-9]+', question.lower())) + ' '
    matches = [key for key, (aliases, _) in CANDIDATES.items()
               if any(' ' + alias + ' ' in words for alias in aliases)]
    return matches[0] if len(matches) == 1 else None


def review(question, revision=CUTOFF, *, candidate_id=None):
    index = Index(include_tables=True, revision=revision, include_agent=True)
    hits = index.search(question, 'hybrid', k=3)
    proposals = []
    if candidate_id is not None and candidate_id not in CANDIDATES:
        raise ValueError(f'Unknown experiment candidate ID {candidate_id!r}')
    candidate = candidate_id if candidate_id is not None else resolve(question)
    files = CANDIDATES[candidate][1] if candidate else ()
    # Retrieve supporting citations by candidate identity within the cutoff.
    # Semantic hits remain available as context and cannot authorize another
    # candidate's receipt. Each file must be linked from the report at cutoff.
    seen = set()
    for hit in index.passages:
        if hit['path'] != 'research/agent/README.md':
            continue
        for filename in re.findall(r'\]\(([\w-]+\.json)\)', hit['text']):
            if filename not in files or filename in seen:
                continue
            seen.add(filename)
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
            for cap, baseline in record['baseline']['caps'].items():
                for error, before in baseline.items():
                    after = record['retrieval']['caps'][cap][error]
                    if after > before:
                        regressions.append(f'cap{cap}_{error}')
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
    return dict(question=question, resolved_candidate=candidate, identity_source='run_id' if candidate_id is not None else 'question_alias', revision=index.revision, retrieved=hits,
                overall_decision=('insufficient_evidence' if not proposals else
                                  'reject' if any(p['decision']=='reject' for p in proposals)
                                  else 'requires_fresh_validation'),
                status='candidate_evidence_found' if proposals else 'insufficient_candidate_evidence',
                reviews=proposals)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('question', nargs='?', default=QUESTION)
    parser.add_argument('--revision', default=CUTOFF)
    parser.add_argument('--candidate-id', choices=sorted(CANDIDATES),
                        help='Authoritative candidate from a structured run record')
    args = parser.parse_args()
    print(json.dumps(review(args.question, args.revision, candidate_id=args.candidate_id), indent=2))
