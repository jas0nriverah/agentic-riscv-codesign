# AES reverse-subtraction miss: training support

The65-cell `sub(addi(0,-16),in0)` target predicted at38.42 has neither a matching normalized structure nor an identical217-feature vector in the1937-row fitting population. The closest training example by training-standardized RMS feature distance is a different OR/XOR/right-shift formula labeled33 cells;96 feature values differ.

This rules out an exact feature collision with a training row as the immediate explanation. It supports testing coverage, but does not prove coverage is the sole cause, guarantee forest learning, or establish that the features are sufficient. Distance is descriptive, not calibrated uncertainty.

`outcome.json` retains the nearest10 formulas/labels/distances, complete match checks and target feature hash. `target-features.npz` and `columns.json` preserve the target vector and order. Original feature columns are aligned by name before combining with the272 targeted training rows. No model fits or new target measurements occur in this diagnostic; the AES label is consumed evidence.
