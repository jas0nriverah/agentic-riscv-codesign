"""Retrieve published experimental evidence at a fixed Git revision."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

ROOT = Path(__file__).resolve().parents[2]
REVISION = 'b6cd37c727781e58a264d3c24a3d8d8e2a9f91b0'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True)


def corpus():
    names = git('ls-tree', '-r', '--name-only', REVISION, 'results').splitlines()
    passages = []
    for name in names:
        path = Path(name)
        if len(path.parts) != 3 or path.name != 'README.md':
            continue
        lines = git('show', f'{REVISION}:{name}').splitlines()
        heading = ''
        for number, line in enumerate(lines, 1):
            if line.startswith('#'):
                heading = line.lstrip('# ')
            elif len(line.split()) >= 8 and not line.startswith(('|', '    ')):
                passages.append(dict(path=name, line=number, heading=heading, text=line))
    return passages


class Index:
    def __init__(self):
        self.passages = corpus()
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        docs = [f"{p['heading']} {p['text']}" for p in self.passages]
        self.words = self.vectorizer.fit_transform(docs)
        self.projection = TruncatedSVD(n_components=32, random_state=42)
        self.latent = normalize(self.projection.fit_transform(self.words))

    def search(self, query, method, k=3):
        vector = self.vectorizer.transform([query])
        if vector.nnz == 0:
            return []
        lexical = (self.words @ vector.T).toarray().ravel()
        semantic = (self.latent @ normalize(self.projection.transform(vector)).T).ravel()
        scores = {'lexical': lexical, 'latent': semantic, 'hybrid': (lexical + semantic) / 2}[method]
        sources = set()
        hits = []
        for i in np.argsort(-scores, kind='stable'):
            passage = self.passages[i]
            if scores[i] <= 0 or passage['path'] in sources:
                continue
            sources.add(passage['path'])
            hits.append(dict(**passage, revision=REVISION, score=float(scores[i])))
            if len(hits) == k:
                break
        return hits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('query', nargs='?')
    parser.add_argument('--evaluate', action='store_true')
    parser.add_argument('--method', choices=['lexical', 'latent', 'hybrid'], default='lexical')
    args = parser.parse_args()
    index = Index()
    if args.evaluate:
        queries = json.loads(Path(__file__).with_name('queries.json').read_text())
        output = {}
        for method in ('lexical', 'latent', 'hybrid'):
            ranks = []
            for query, expected in queries:
                paths = [p['path'] for p in index.search(query, method)]
                source = f'results/{expected}/README.md'
                ranks.append(paths.index(source) + 1 if source in paths else None)
            output[method] = dict(ranks=ranks, hit_at_3=sum(bool(r) for r in ranks)/len(ranks),
                                  mrr_at_3=sum(1/r for r in ranks if r)/len(ranks))
    elif args.query:
        output = index.search(args.query, args.method)
    else:
        parser.error('Supply a question or --evaluate')
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
