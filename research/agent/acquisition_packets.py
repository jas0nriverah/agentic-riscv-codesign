"""Retrieve historical context for a retrospective hardware-policy choice task."""
import json
from retrieve import Index, git

REV = '40020dfe74752c27805a24124431cc149e5f8d1c'
SOURCE = 'research/agent/acquisition-sensitivity.json'


def packets():
    index = Index(revision=REV, include_agent=True)
    data = json.loads(git('show', f'{REV}:{SOURCE}'))['metrics']
    tasks = []
    for cap in (32,64,128):
        question = (f'For cap{cap}, choose diversity or uniform random acquisition to minimize mean '
                    'false acceptances across the three random acquisition draws on the recorded folds.')
        arms = {'none':[]}
        for method in ('lexical','hybrid'):
            arms[method] = index.search(question,method,k=3)
        counts = {k:v['caps'][str(cap)][0] for k,v in data.items()}
        tasks.append(dict(question=question,cap=cap,context=arms,counts=counts))
    return dict(revision=REV,source=SOURCE,tasks=tasks)


if __name__ == '__main__':
    print(json.dumps(packets(),indent=2))
