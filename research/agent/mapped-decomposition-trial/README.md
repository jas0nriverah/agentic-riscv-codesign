# Mapped-resource target decomposition: not promoted

Separating mapped LUT demand and packing increment does not resolve the current model's regressions. It slightly improves mixed-arithmetic and synthetic-addition MAE, while worsening xxHash, LZ4 and boundary averages. Standard budget-error counts remain unchanged, but subgroup and tail regressions fail the declared gate.

| Consumed panel | Current MAE | Decomposed MAE |
|---|---:|---:|
| Mixed arithmetic | 0.8244 | 0.8105 |
| xxHash | 2.2361 | 2.3095 |
| Synthetic addition | 0.4775 | 0.4491 |
| LZ4 | 0.1313 | 0.1393 |
| Boundary | 1.8614 | 1.8829 |

Units: packed ICESTORM_LC cells. Constants and composition remain unchanged. These results are from consumed development panels, not independent validation.

Two64-tree fits use the original112 training circuits and eight pre-mapping input features. The positive linear base stays fixed. One forest learns mapped LUT count minus the clipped linear prediction; the other learns packed-minus-mapped-LUT count. Inference sums the base and both predicted components, clipping only the final total to zero. Measured mapped counts are never inference inputs. Routing and support are unchanged. The plan was frozen in87f5ec4a before fitting; no hyperparameter or threshold search occurred.

Two artifact tests replay every changed evaluation prediction from the saved model using only eight input features, verify input dimensions, and compare every subgroup's standard32/64/128 budget counts and support. Training predictions also replay exactly after saving. All regressions remain in `outcome.json`.

This rejects this specific fixed-base decomposition, not all multi-target or synthesis-aware approaches. It does not isolate whether a separately refitted linear base would help. The small gains do not justify promotion or spending reserved validation circuits. Serving would require128 residual/overhead trees instead of64; latency was not measured. No new synthesis or model promotion.
