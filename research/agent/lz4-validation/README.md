# LZ4 application-derived circuit validation

**The commuted addition extension passes every prespecified endpoint on all six novel extracted circuits.** Two changed predictions improve; four predictions are unchanged. This small, label-blind application-adaptation test does not establish full-decoder or deployment performance.

| Metric | Original targeted router | Commuted extension |
|---|---:|---:|
| Estimated circuits | 6/6 | 6/6 |
| Abstentions | 0 | 0 |
| Pooled MAE, packed ICESTORM_LC cells | 9.910411 | 0.776057 |
| Worst underprediction | 31.217742 | 2.535554 |
| Worst overprediction | 0.108717 | 0.108717 |
| Cap64 false acceptances | 1 | 0 |
| Other five budget-error counts | 0 each | 0 each |
| Commuted-add subgroup MAE (2 circuits) | 29.375944 | 1.972884 |
| Other subgroup MAE (4 circuits) | 0.177644 | 0.177644 |

## What was tested

The [pinned LZ4 decoder inventory](../lz4-application/README.md) contains nine distinct extracted formulas, six normalized-new. All six novel formulas were selected before predictions or labels. The new syntax rule was chosen after inspecting that unlabeled inventory; therefore this is not a wholly blind source-held-out pipeline evaluation.

The same 96-row addition model from the synthetic validation was reused with zero fits. Both routers received each original formula's actual partial-synthesis features. No expression canonicalization, swapped netlist, or assumed hardware-cost equivalence was used. Only two commuted-add cases changed expert; all four other cases preserve the original response exactly.

## Reproducible evidence

Protocol committed at `6129df07`; all predictions, abstentions, features and copied model bytes at `f8f95975` before measurements. Six partial extractions, six full synthesis/pack measurements, one worker, zero fits and **2,136 sampled RTL comparisons**. Twelve targeted router/interface tests pass.

`lz4_validation.py audit` reconstructs features, checks feature/measurement RTL identity, verifies packed-cell counts against netlists and logs, authenticates frozen sources and replays both saved router responses exactly. `audit.json` includes matching denominators, both subgroup metrics and an empty regression list. The measurement harness's numerical `control` field is not the original targeted-router reference; use the two arms in `targeted-freeze.json` and `audit.json` for this comparison.

## Limits and next evidence

The ELF was only disassembled, never executed; it uses dummy memory-function addresses. The six formula results are not decoder correctness, frequency-weighted area, throughput or CPU speedup evidence. Address-like constants can depend on code layout. The commuted subgroup contains only two related formulas, so zero observed budget errors cannot establish a deployment guarantee.

The extension remains experimental. Next, test boundary stress and operand/shift variations under a frozen protocol, and make these results available to the evidence agent with their two-case subgroup and six-case application scope intact. Do not pool this result with the sixteen-circuit synthetic panel to imply independent application replication.
