# Fresh-question validation of neural report retrieval

The fixed neural reranker improves complete relevant-source evidence coverage from4/6 to5/6 questions, with no query-level regression. One structural-comparator question still fails despite its evidence being in the candidate pool.

| Fixed pipeline | Complete /6 | Required facts /24 |
|---|---:|---:|
| Hybrid top6 | 4 | 16 |
| Hybrid top6 + report links | 4 | 16 |
| Neural top6 | 5 | 20 |
| Neural top6 + report links | 5 | 20 |

The remaining miss asks about an addition inside the full-width OR operand. The correct comparator-transfer report is present among the40 candidates, but absent from the neural top6 and their linked reports. Thus the failure is ranking/context selection, not missing corpus evidence. Retain it rather than changing this query or tuning on its outcome.

Six new authored questions and24 fact checks were frozen at00dd74dd before retrieval. Candidates were committed at93340cd3 before neural inference. Corpus ea0f39b5, depth40, top6, cross-encoder/ms-marco-MiniLM-L6-v2 and its pinned model revision are unchanged from the prior diagnostic. Both link expansions allow two reports and16,000 added characters per question. Added context totals19,663 characters for hybrid and12,362 for neural. Inference:240 pairs,7.29 seconds, two CPU threads, batch8,512-token truncation. No training or hardware synthesis.

This is fresh-query authored development validation: the author knows the reports. Literal fact presence is not semantic entailment, correct answer generation, independent human judgments or evidence of statistical superiority. The sample is small and one query still fails. A generic retrieval result must not override the candidate-specific deterministic reviews. No default agent behavior changes in this experiment.

Next implementation should expose this measured pipeline as an explicit bounded retrieval option with pinned-model checks, context provenance and failure handling, while preserving deterministic model-review decisions. Further evaluations should test actual grounded answers and abstention, not only source presence.

Plan, candidate, neural-output and summary JSON files are located one directory above this report. `validate_rerank_context.py build` and `score` replay the evaluation around `rerank_holdout.py`; completed builder/scorer outputs refuse overwrite.
