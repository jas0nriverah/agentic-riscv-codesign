# Nested report indexing in the evidence agent

The agent's default hybrid search now includes nested experiment reports. Previously those reports could be attached through explicit candidate links but could not be found by the default free-form search index.

| Query set | Current index: complete / facts | Nested index: complete / facts |
|---|---:|---:|
| Four recent authored questions | 0/4 · 0/16 | 1/4 · 9/16 |
| Eight reused historical questions | 0/8 · 0/32 | 5/8 · 23/32 |

Both arms use the same pinned corpus revision `5c403a71`, fusion, depth40 and six returned passages. Required facts count only within explicitly relevant sources. All questions target nested reports, so zero facts in the old index primarily demonstrates document exclusion; this is **not a general retrieval benchmark or proof of improved answer quality**. Historical questions are consumed development cases. There are no LLM calls, model training or synthesis jobs.

## Remaining failure

Nested search reaches the correct source for all four recent questions, but only one retrieves all required facts. For the synthetic-addition question it finds the report without any of the four specified result/scope facts. LZ4 retrieval misses the changed-case count and numerical result. The routing-headroom question misses the concentration statistic. Ranking and passage completeness remain problems after fixing corpus coverage.

Explicit candidate-linked reports remain enabled and authority stays with the revision-bound deterministic review. The actual agent output is retained in `nested-agent-answer.json`; the decision remains `requires_broader_validation`, with execution disabled. Four companion reports still preserve the negative history and evidence scopes.

## Protocol and checks

Original plan committed at `61a02d62`. Preflight found an unsatisfiable literal rubric: the training report says original80 plus16 rows rather than the requested literal96 rows. The corrected phrase in `plan-v2.json` quotes the actual report; original plan retained. Correction committed at `621b5f15` before completed scores were inspected. All rubrics are checked against the complete nested corpus before scoring.

`evaluate_addition_retrieval.py` preserves complete hits and missing facts in `outcome.json`. Its elapsed timings are not a fair index-build performance comparison because the nested preflight index is reused; do not interpret them as speed measurements. Fourteen focused tests passed, covering nested-index invocation, deterministic review authority, neural-context safeguards and candidate evidence. No production ML weights changed.
