# Frozen-model composition transfer

**Passes this panel's full gate against both references.** The exact saved64-row models were tested without retraining on16 normalized-new formulas: left shift2, right shift5, OR after subtraction, and XOR before subtraction, crossed with four prescribed constants.

| Fresh composition endpoint | Count forest | Supported positive | Supported residual |
|---|---:|---:|---:|
| Packed-cell MAE | 1.729492 | 1.219248 | 1.159208 |
| Worst underprediction | 1 | 1 | 1 |
| Worst overprediction | 4.03125 | 4.03125 | 4.03125 |
| Cap32/64/128 false acceptances/rejections | 0 | 0 | 0 |

Residual MAE improves32.97% against the forest and4.92% against the positive model. Left-shift and XOR-input subgroup errors improve against both references; right-shift and OR subgroups are unchanged. Eight of16 circuits fall outside training coordinate ranges and use the unchanged forest. This is partial composition coverage, not universal generalization.

The previous fresh constant panel still fails worst underprediction against the forest. This new passing panel does not erase that failure or establish production readiness. Both panels remain preserved; no model promotion or application/CPU-speedup claim.

Plan committed at805ea1a6 and predictions/policies at0b7ab022 before labels. Saved model bytes are unchanged. Zero fits,16 partial-synthesis feature extractions,16 full synthesis/pack labels,one worker,5,696 sampled RTL comparisons. All predictions, features, RTL identity, packed counts/logs and measurement-policy selections replay in `audit_prelut_trial.py`.

## Measurement-policy result

With four previously frozen selections revealed, residual workflow MAE is1.087900 for disagreement and1.033991 for boundary proximity. Boundary proximity is better here, reversing the previous fresh parameter panel's ranking. All raw models already have zero tested budget errors, so neither policy's feasibility-error prevention is established. Full validation required all16 measurements, not only the four deployment selections per policy.

Next: assess applicability and accuracy on a held-out application source, with frozen models and complete-pool reporting. Preserve the eight fallback cases and the earlier tail regression when judging readiness. These newly measured labels become consumed if used to revise the model.

```sh
.venv/bin/python research/agent/audit_prelut_trial.py research/agent/prelut-composition-validation
```
