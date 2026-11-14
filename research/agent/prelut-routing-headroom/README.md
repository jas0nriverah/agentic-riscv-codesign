# Where routing stops helping

**Prioritize chained-addition predictor coverage over further expert-routing tuning.** On the two consumed evaluation panels, switching between the existing supported experts has little or no remaining numerical headroom.

| Consumed panel | Estimated cases | Router MAE | Best supported expert MAE using labels | Maximum relative MAE reduction |
|---|---:|---:|---:|---:|
| Constant transfer | 16/16 | 0.041054 | 0.037292 | 9.16% |
| Composition | 8/16 | 0.314509 | 0.256445 | 18.46% |
| Mixed composition | 12/16 | 3.351937 | 3.305583 | 1.38% |
| Reserved xxHash | 16/16 | 8.161323 | 8.161323 | 0% |

These are **label-assisted diagnostic values, not predictions from a usable model**. For each already predicted circuit, the diagnostic chooses the more accurate supported expert using its known packed-cell label. It retains structural-router abstentions. Both unrestricted supported choice and choice restricted to matching 32/64/128 budget decisions give the same MAEs on these panels. This bounds selection between these two frozen experts; it does not bound retraining, blends, new features or other models. A minimum-MAE oracle also does not guarantee every directional error tail improves.

## Error concentration

84.56% of mixed-panel absolute error and 100% of reserved-xxHash absolute error occur where the alternate expert abstains. Routing cannot repair those rows under the supported-expert policy.

| Circuit | Measured cells | Predicted cells |
|---|---:|---:|
| `add(in0,addi(in1,1064))` | 95 | 62.0586 |
| `add(in0,addi(in1,1969))` | 95 | 69.0626 |
| `add(in0,addi(in1,1615))` | 95 | 69.0626 |
| `add(slli(in0,9),addi(in1,65535))` | 86 | 71.8375 |
| `add(slli(in0,9),addi(in1,-257))` | 85 | 97.4347 |

The first row is the retained cap64 false acceptance. Preserving its budget decision preserves the mistake. The opposite error directions in shifted additions also rule out a universal upward correction as an established solution.

## Next experiment

Expand predictor training coverage for two-input chained additions, including shifted operands and signed/bit-pattern variation in constants. Keep the reverse-subtraction specialist frozen. Compare revised predictions on consumed panels before freezing a genuinely new validation panel. Check MAE, each subgroup, both error tails, all six budget mistake counts and abstention coverage. No correction or model promotion follows from this diagnosis alone.

## Reproducibility

`prelut_routing_headroom.py` replays both saved expert artifacts and records source hashes, all row identities, labels, predictions and conditional metrics in `outcome.json`. It asserts identical predicted-case denominators and unchanged budget mistakes for the constrained oracle. Ten targeted tests pass. Zero fits, zero new labels, no production changes. All inputs are consumed research data; no independent evaluation claim.
