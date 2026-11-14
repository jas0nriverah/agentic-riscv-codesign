# Restricting retrieval to addition training circuits: rejected

The32-row addition-only pool does not fix retrieval's cross-panel regressions. It leaves six panels' predictions identical to the112-row pool, changes five boundary predictions, and introduces two cap64 false acceptances in that boundary panel.

| Boundary endpoint | Full training pool | Addition-only pool |
|---|---:|---:|
| MAE, packed cells | 0.8168 | 1.0364 |
| Prediction for case9 (measured65) | 66.3323 | 63.1064 |
| Prediction for case10 (measured65) | 64.4585 | 63.0182 |

The current forest's boundary MAE is1.8614, but lower pooled error does not justify new budget mistakes. Restricting neighbors by surface syntax removes useful examples for some high-shift cases. This observation does not establish which learned metric or structural representation would generalize better.

Only the eligible retrieval pool changes: the frozen positive base, all112-row distance scales, three-neighbor rule, residual labels, query routing and original support are preserved. Plan01c827ea precedes evaluation. Neighbor indices refer to the32-row pool; `original_training_indices` maps them back to the verified112-row training manifest. No forest fits, new synthesis, embedding training or hyperparameter search.

Two artifact tests verify pool membership, unchanged scales, index mapping, neighbor bounds and the retained budget failure. Results remain consumed development evidence. The current predictor stays unchanged and reserved validation remains unused. Do not claim addition-only retrieval is inherently safer than cross-domain retrieval.
