# Fresh mixed-composition selective validation

**Preservation works; router is not uniformly more accurate.** Models and routing were unchanged for16 normalized-new circuits across four forms: reverse subtraction after left shift3, multiplication after XOR/shift, shifted addition, and XOR around reverse subtraction.

| Selective arm | Estimates | Abstentions | Conditional MAE | Unresolved after4 measurements |
|---|---:|---:|---:|---:|
| Original specialist | 8 | 8 | 0.77622 | 4 |
| Expanded expert | 12 | 4 | 3.31735 | 0 |
| Routed experts | 12 | 4 | 3.35194 | 0 |

The specialist MAE uses a different eight-case denominator and must not be ranked directly against the other12-case values. On the eight common specialist cases, routed outputs reproduce exactly. On the12 cases common with the expanded expert, routing worsens MAE3.31735→3.35194; both tails are unchanged. All predicted subsets have zero false acceptances and one cap64 false rejection. The remaining false rejection is not removed by measuring abstentions.

All four unfamiliar multiplication cases cause abstention for both expanded and routed arms. Their fixed four-measurement queues cover these cases. Thus the workflow has12 estimates plus4 measurements, **not16 ML predictions or16 certified successes**. The full experiment measured all16 circuits to evaluate predicted errors too. Conditional metrics exclude abstentions and are not all-case prediction metrics.

Plan committed at23115b0c; predictions, abstentions, model bytes and queues atade9b39e before labels. Zero fits,16 partial-synthesis extractions,16 full synthesis/pack measurements,one worker,5,696 sampled RTL comparisons. `audit_selective_router.py` checks hashes, regenerated graph descriptors, feature/measurement RTL identity, packed counts/logs and exact replay of all48 response objects and all queues.

Freshness is relative to recorded normalized formulas; this is synthetic composition validation, not another application. No production promotion. The strict accuracy comparison against expanded inference still fails, while preservation and explicit unresolved accounting succeed. Future routing changes consume this panel and need fresh validation; keep the whole-panel and common-case tradeoffs visible.
