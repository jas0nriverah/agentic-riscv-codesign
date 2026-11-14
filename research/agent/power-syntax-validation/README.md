# Operand-order and input-renaming robustness

The frozen specialist predicts all16 measured variant totals exactly. Current-reference MAE is3.83537 packed cells; specialist MAE is0. Cap64 false acceptances fall2→0, with no worse error count across integer caps1..2048.

The cohort consists of outer-add operand swaps and input-role renamings at shifts3,9,18,27 for the same two constants. These are syntactically new but deliberately **semantically related to previously measured computations**. They test synthesis robustness, not independent new circuit-family or application transfer. Eight cases test operand order; eight test input-role renaming.

Plan1adbd8c3 precedes extraction; paired predictions were committed in4ff6a3eb before full labels. All16 circuits passed5,696 RTL comparisons. Archive checks recount packed cells, verify logs and RTL identity, and replay frozen predictions. No coefficients, inference rules or sample choices changed after labels. One worker,16 partial and16 full measurements, zero fits.

Two artifact tests replay the public research wrapper against every measured label, verify the8/8 variant balance and check both audits. The reference is the frozen112-row residual model. `exact-audit.json` is authoritative; legacy-router comparisons remain provenance only. No production promotion or claim about unseen constants, low-shift extrapolation, different synthesis tools or CPU speedup.
