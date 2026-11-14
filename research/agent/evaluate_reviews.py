"""Exact evidence-set evaluation. Empty expected sets require abstention."""
import json
from pathlib import Path

from review_proposal import review


def evaluate():
    cases = json.loads(Path(__file__).with_name('review-cases.json').read_text())
    rows = []
    for question, expected in cases:
        result = review(question)
        actual = sorted({Path(item['source']).name for item in result['reviews']})
        rows.append(dict(question=question, expected=expected, actual=actual,
                         correct=actual == sorted(expected), verdict=result['overall_decision']))
    return dict(exact_matches=sum(r['correct'] for r in rows), cases=rows)


if __name__ == '__main__':
    print(json.dumps(evaluate(), indent=2))
