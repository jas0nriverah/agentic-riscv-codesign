# Does structural support identify useful acquisition targets?

**Not reliably in these consumed samples.** Unsupported shapes have worse mean error on QOI but lower error on jsmn and heatshrink. Structural coverage should not be used alone to allocate the next synthesis budget.

| Application sample | Unsupported n / MAE | Supported n / MAE |
|---|---:|---:|
| QOI | 26 / 3.04942 | 25 / 0.39563 |
| jsmn | 7 / 1.64476 | 9 / 2.66227 |
| heatshrink | 7 / 0.00619 | 6 / 0.33896 |

The support definition masks constants and normalizes commutative operand order and input renaming. The jsmn variable-shift miss is structurally supported, but its high-cost constant class was absent; masking constants hides that distinction. Seven unsupported heatshrink structures are almost exact predictions. QOI's unsupported group contains all recorded cap32/64 false acceptances, but support alone does not rank them effectively.

A fixed four-circuit selection by lowest support count, with SHA256 tie-breaking, captures less existing absolute error than uniform random selection's analytical expectation in every application:

| Sample | Support selection: error captured | Uniform expectation |
|---|---:|---:|
| QOI | 2.60333 | 6.99418 |
| jsmn | 7.16333 | 8.86844 |
| heatshrink | 0.04333 | 0.63910 |

These are sums of existing absolute errors, not resulting MAE improvements after training. The uniform column is the exact expected captured sum for a uniformly drawn size4 subset, not an executed acquisition/training comparison. No statistical superiority claim follows from three small, different static application samples.

The analysis is retrospective and label-aware only for scoring; selection ignores labels and predictions. Tests verify selection invariance to labels/order, the analytical random expectation, oracle accounting and zero-error handling. All row-level values and source hashes are retained in `outcome.json`. Six tests pass across this diagnostic and support normalization. No fits or new measurements.

Next acquisition design should distinguish parameter classes within structures, test measured disagreement or boundary-sensitive signals against matched random selection, and validate on new applications. Do not simply add every structurally absent pattern or interpret a support count as calibrated uncertainty. Existing samples are consumed development evidence.
