# Budget-aware measurement replay

Four saved model variants agree on some wrong budget decisions. Agreement is not a safety certificate, and disagreement prioritization does not beat boundary proximity in this replay.

| Workflow | Simulated measurements | Automated decisions | Unresolved | False accepts | False rejects |
|---|---:|---:|---:|---:|---:|
| Current point predictor | 0 | 720 | 96 | 5 | 11 |
| Disagreement priority | 224 | 496 | 96 | 1 | 0 |
| Boundary proximity | 224 | 496 | 96 | 1 | 0 |

These are **circuit–cap pairs**, not independent circuits: 102 circuits across seven consumed panels, each checked at eight caps (32, 64, 80, 81, 84, 89, 95, 128). Each panel/cap receives at most four simulated measurements. Known synthesis labels replace selected decisions; no measurements actually run. Extra caps come from the previous error diagnostic, so this is post-hoc analysis, not independent validation or a deployment risk estimate.

Ranking receives only predictions, cap and row position. Disagreement is prioritized first; proximity to the requested cap breaks ties. The comparison ranks proximity alone. Unsupported rows remain unresolved unless measured. The four models share substantial training data and architecture.

Requiring unanimous decisions after selection produces identical results: every supported disagreement already fits within the measurement budget. Before selection, ten circuit–cap pairs have wrong unanimous decisions. One false acceptance survives both policies on the boundary panel at cap89. Thus consensus adds no protection in this experiment.

No model promotion, new labels or fits. The next useful policy must address shared underprediction, rather than merely adding correlated committee votes. Prospective testing must freeze acquisition rules before revealing new labels and account for failed measurements and abstentions.

`outcome.json` records selections, denominators, source hashes and all panel/cap results. Its `measured` field means simulated label lookup; `wrong_unanimous` is counted before measurement. Four unit tests cover disagreement ordering, unsafe agreement, unresolved cases, equality and invalid input. Reproduce in a separate copy (the runner refuses to overwrite its artifact): `python research/agent/budget_consensus_audit.py`.
