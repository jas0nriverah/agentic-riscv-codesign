"""Exact evidence-set evaluation. Empty expected sets require abstention."""
import argparse
import json
from pathlib import Path

from review_proposal import review


def evaluate(filename="review-cases.json"):
    cases = json.loads(Path(__file__).with_name(filename).read_text())
    rows = []
    for question, expected in cases:
        result = review(question)
        actual = sorted({Path(item['source']).name for item in result['reviews']})
        rows.append(dict(question=question, expected=expected, actual=actual,
                         correct=actual == sorted(expected), verdict=result['overall_decision']))
    return dict(exact_matches=sum(r['correct'] for r in rows), cases=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--challenge', action='store_true')
    args = parser.parse_args()
    filename = 'review-challenge.json' if args.challenge else 'review-cases.json'
    print(json.dumps(evaluate(filename), indent=2))
