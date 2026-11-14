# Reverse-subtraction coverage after AES failure

**Not promoted.** Sixteen new training measurements substantially improve the fresh related-template panel and consumed AES accuracy, but create a heatshrink budget mistake and fail the full error-tail contract.

| Fresh16-circuit endpoint | Original1937 | Added coverage1953 |
|---|---:|---:|
| Packed-cell MAE | 16.09688 | 1.24104 |
| Worst underprediction | 26.80333 | 4.77333 |
| Worst overprediction | 0.09333 | 0.80333 |
| Cap64 false acceptances | 4 | 2 |
| Other cap32/64/128 errors | 0 | 0 |

All four subgroup means improve. The generic panel audit passes aggregate/subgroup/budget checks, but `contract-gate.json` rejects the worst-overprediction increase. Two fresh false acceptances remain.

Consumed AES MAE falls3.85890→1.53739. Consumed heatshrink MAE increases0.15978→0.16131 and cap64 false acceptances increase0→1. The latter is the previously identified66-cell `addi(or(in0,in1),1)` near-boundary example. Other retained panels show mean, subgroup or tail regressions; all are retained in `consumed-summary.json`. Improved AES performance is development replay, not new application transfer.

Training targets constant-minus-input with direct, shifted, XOR-combined and right-shifted inputs. The consumed AES constant−16 is excluded from the new train/test selection. Related parameter samples are selected by fixed SHA256 ordering before labels. This is not proof against every semantic overlap or an independent application test.

Plan committed at970065a6; predictions at96e69d49 before reserved labels. Two fixed300-tree fits,217 features, one worker,16 training plus16 validation synthesis/pack jobs;11,392 sampled RTL checks pass. The original baseline exactly replays all ten recorded panels, including heatshrink and AES. Training and validation netlist/log packed counts are audited. All frozen experiments remain intact.

Next: address the actual new heatshrink false acceptance and remaining reverse-subtraction failures, preserving application endpoints. Structural routing is a hypothesis to validate prospectively, not permission to promote the global coverage model. Replay with `reverse_sub_coverage.py prepare`, `train`, `freeze`, `test` in a checkout without completed outputs.
