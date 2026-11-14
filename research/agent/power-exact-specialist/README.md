# Exact affine specialist: development gate passes

All16 training labels satisfy the exact relation `packed cells = 95 − 3 × shift`. Rational derivation and verification yield integer coefficients, eliminating floating-point budget-boundary errors without rounding predictions or adding a budget tolerance.

| Consumed endpoint | Current model | Exact specialist |
|---|---:|---:|
| Boundary MAE, packed cells |1.86137 |0.54192 |
| Changed circuits |— |2 of102 |
| Other100 predictions |Reference |Exactly preserved |
| Any worse error count at integer caps1..2048 |— |None |

The specialist retains the previously declared narrow scope: exact addition syntax, the two signed constants measured in the training cohort, and shift0..29. Both changed cases are shifts0/1, explicitly outside the measured training range2..29. This scope was motivated by consumed errors; the results are not independent validation or a universal synthesis law.

Planbe265a36 freezes the rational method before evaluation. Derive the line from two distinct training shifts, verify every training label exactly, require integer coefficients, and fail closed otherwise. No hand-set coefficient, prediction rounding, budget epsilon, forest fit or new synthesis. Model coefficients and predictions remain JSON integers.

Three tests cover exact coefficients, cap equality, input order/duplicates, contradictory labels, non-affine targets and noninteger coefficients. `audit_power_exact_budgets.py` checks every integer cap1..2048 against the original predictor; `integer-cap-audit.json` retains all improved/worse caps. Existing subgroup/tail checks also pass. No promotion yet.

Next required evidence: freeze the specialist and current reference on fresh same-family circuits before measuring their labels. Test interpolation separately from extrapolation or syntax variants, retain failures, and do not label a narrow synthetic validation as independent application transfer. The old reserved16 near-extreme-constant circuits do not establish coverage for these exact constants.
