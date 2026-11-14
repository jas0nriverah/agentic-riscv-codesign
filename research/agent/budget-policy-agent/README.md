# Budget-policy evidence agent

The read-only agent now accepts `--candidate budget_policy`. It recomputes the pinned acceptance-margin experiment from saved predictions and measured targets, verifies source hashes and panel/cap counts, and exposes both errors and deferred decisions as evidence IDs. Retrieval supplies context; it cannot approve execution or change the review decision.

| Reviewed result | Point model | Acceptance margin |
|---|---:|---:|
| False acceptances | 5 | 0 |
| False rejections | 11 | 11 |
| Unresolved circuit–cap pairs | 96 | 158 |

Decision: **requires independent validation**. Model-accuracy improvement and calibrated-safety flags are both false. The underlying regression predictions are unchanged. These are816 repeated circuit–cap pairs from102 consumed circuits.

`answer.json` is an actual CLI response to a question asking whether this certifies safe budgets or improves accuracy. It contains six retrieved passages, three explicitly linked reports and five recomputed evidence items. This is a structured deterministic review plus retrieval, not a free-form LLM answer or a benchmark of general reasoning quality. The CLI also now exposes the already implemented `hybrid_reports` option.

Seven targeted tests passed for review routing, numerical tradeoffs, held-out-label exclusion and decision semantics. No new model fits or measurements. Run: `python research/agent/evidence_agent.py 'What does the acceptance margin improve, and at what cost?' --candidate budget_policy`.
