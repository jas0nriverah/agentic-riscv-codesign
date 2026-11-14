# Fresh-query report-context evaluation

Linked experiment reports improve evidence completeness on this authored query set. Automatically expanding the source document does not improve it and costs substantially more context. Defaults remain unchanged.

| Strategy | Complete queries /8 | Required facts found /32 | Added characters, total |
|---|---:|---:|---:|
| Nested hybrid search, top6 | 5 | 23 | 0 |
| Search + linked reports | 6 | 24 | 34,406 |
| Search + source and linked reports | 5 | 23 | 96,499 |

Both expansion arms allow at most two reports and16,000 added characters per question. There are no model fits, synthesis jobs or external inference calls. Five context-expansion tests pass, including global budget, duplicate suppression, truncation, source restoration and path validation.

Eight new questions and32 literal evidence checks were fixed in commit6430191c before retrieval. Corpus revision3d15b13b is pinned. Each rubric was verified satisfiable in the complete corpus; facts count only when present in an explicitly relevant source. This is authored development evaluation, not independent user relevance judgments, semantic entailment, answer quality or model accuracy. The rows preserve complete retrieved passages, expansion source hashes and missing facts.

## Failure analysis

- The embedded-decompressor paraphrase never reaches the heatshrink report: all four required facts are missing in all arms. Context expansion cannot repair missing retrieval.
- The shift-router safety question similarly misses its specific report; unrelated earlier router experiments and overview content dominate.
- Linked expansion recovers the initial comparator gain for the cross-experiment question. Source-first expansion instead spends its entire character allowance on the long root research overview and misses that fact.
- Root overview expansion consumes the source-first allowance on several queries; more context is not necessarily more relevant evidence.

Retain source expansion as opt-in experimental behavior (`include_source=True`), not the production default. The next experiment should distinguish experiment reports from overview pages and test semantic retrieval for the missed paraphrases. These eight queries are now consumed development evidence; a revised policy needs new questions before a general improvement claim.

Reproduce with `.venv/bin/python research/agent/evaluate_report_holdout.py` in a checkout without the completed output file. Plan and result files reside one directory above this report. Existing outputs refuse overwrite.
