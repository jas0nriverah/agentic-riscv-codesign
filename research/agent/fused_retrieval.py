"""Fixed reciprocal-rank fusion of paragraph and section hybrid searches."""
import argparse
import json
from retrieve import Index
from section_retrieval import SectionIndex

class FusedIndex:
    def __init__(self,revision,depth=10,include_nested=False):
        if type(depth) is not int or depth < 1: raise ValueError("depth must be positive")
        self.depth=depth
        self.paragraph=Index(include_tables=True,revision=revision,include_agent=True,include_nested=include_nested)
        self.section=SectionIndex(revision,include_nested=include_nested)
        self.revision=self.paragraph.revision
    def search(self,query,k=3):
        if k<=0: return []
        records={}; scores={}; ranks={}
        for name,index in [('paragraph',self.paragraph),('section',self.section)]:
            for rank,hit in enumerate(index.search(query,'hybrid',k=self.depth),1):
                key=(hit['path'],hit['heading'])
                records[key]=hit
                scores[key]=scores.get(key,0)+1/(60+rank)
                ranks.setdefault(key,{})[name]=rank
        keys=sorted(scores,key=lambda key:(-scores[key],key))[:k]
        return [dict(**{a:b for a,b in records[key].items() if a!='score'},score=scores[key],component_ranks=ranks[key]) for key in keys]

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('query'); p.add_argument('--revision',default='77491c46'); a=p.parse_args()
    print(json.dumps(FusedIndex(a.revision).search(a.query),indent=2))
