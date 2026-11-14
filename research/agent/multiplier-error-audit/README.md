# Multiplier error diagnosis

The current arithmetic expert has material error on its own multiplier training examples. Additional coverage alone is therefore not yet an established remedy.

| Saved xxHash subset | Circuits | MAE (packed cells) | MAPE | False-acceptance pairs | False-rejection pairs |
|---|---:|---:|---:|---:|---:|
| Training | 4 | 11.3456 | 1.1157% | 21 | 24 |
| Consumed evaluation | 2 | 14.6584 | 1.1014% | 14 | 16 |

Budget counts enumerate every integer cap from 1 through 2,048. These are repeated circuit–budget pairs, not independent circuits or estimated deployment probabilities. All six circuits have zero budget mistakes at the previously reported caps 32/64/128 because those budgets reject both their estimates and their measured areas.

The evaluation overestimate (1329 measured, 1344.1207 predicted) falsely rejects caps 1329–1344. The underestimate (1333 measured, 1318.8039 predicted) falsely accepts caps 1319–1332. MAPE uses each circuit's measured packed-cell count as its denominator and averages percentages within the stated subset.

The arithmetic residual forest uses 64 trees and a minimum of two training rows per leaf. The saved audit records the positive linear component, residual correction, and training population of every reached leaf. Nonzero training error and mandatory leaf averaging motivate a controlled residual-resolution comparison; they do not prove that smaller leaves improve independent accuracy.

Next experiment: keep the 80-row arithmetic training set, linear base, feature bounds, seed and routing fixed; compare minimum leaf size 2 against 1 using one bounded fit. Evaluate all existing panels, subgroup tails and relevant large-budget boundaries before choosing a candidate. These consumed cases can reject a candidate, but cannot establish fresh validation. Freeze any selected candidate before measuring new multiplier circuits.

No fits, new labels, model promotion or CPU-speedup claims were made. Run the audit with the repository environment and `PYTHONPATH=research/agent`; it refuses to overwrite the recorded outcome.
