"""Experimental section-level hybrid retrieval preserving results with caveats."""
import argparse
import json
from sklearn.preprocessing import normalize
from retrieve import Index

class SectionIndex(Index):
    def __init__(self, revision, include_nested=False):
        super().__init__(include_tables=True,revision=revision,include_agent=True,include_nested=include_nested)
        sections={}
        for passage in self.passages:
            key=(passage['path'],passage['heading'])
            if key not in sections: sections[key]=dict(passage)
            else: sections[key]['text']+='\n'+passage['text']
        self.passages=list(sections.values())
        self.words=self.vectorizer.fit_transform([p['heading']+' '+p['text'] for p in self.passages])
        self.latent=normalize(self.projection.fit_transform(self.words))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('query'); parser.add_argument('--revision',default='77491c46')
    args=parser.parse_args()
    print(json.dumps(SectionIndex(args.revision).search(args.query,'hybrid',k=3),indent=2))
