# Neural reranking plus linked evidence

A bounded diagnostic recovers all32 required facts across eight previously consumed questions. This is a promising retrieval candidate, not an independently validated default.

| Strategy | Complete questions /8 | Facts /32 |
|---|---:|---:|
| Previous top6 hybrid search | 5 | 23 |
| Previous hybrid + report links | 6 | 24 |
| Cross-encoder top6 | 7 | 28 |
| Cross-encoder + report links | 8 | 32 |
| Full40-candidate pool ceiling | 8 | 32 |

The fixed depth40 hybrid pool contained the relevant evidence even for both missed paraphrases. Cross-encoder reranking recovered the heatshrink decompressor report. The shift-router question still lacked the specific report in its top6; one-hop report expansion recovered it. This distinguishes candidate recall, ranking and context completeness rather than treating them as one score.

Compute:320 query/passage pairs,9.78 seconds, two CPU inference threads, batch8,512-token limit; no training, hardware synthesis or paid inference. Model `cross-encoder/ms-marco-MiniLM-L6-v2`, pinned revision and ONNX hash in `report-rerank-results.json`. Candidate pool was frozen at ec61c8e8 before reranking. Both neural and baseline expansions retain the same two-report,16,000-added-character per-query limits.

These questions and rubrics were already evaluated in the report-context holdout. The score is therefore retrospective development evidence. Literal phrase presence is not semantic entailment, factual answer quality or independent user relevance. A new frozen query set is required before promoting the combined strategy. No agent default changed.

Artifacts are one directory above this report: `report-rerank-candidates.json`, `report-rerank-results.json`, `report-rerank-coverage.json`. Replay the diagnostic builder/scorer with `report_rerank_diagnostic.py`; reranking uses `rerank_holdout.py` in the isolated ONNX environment. Completed builder/scorer outputs refuse overwrite.
