# Variable-shift miss: equivalence and feature diagnosis

The new jsmn application's largest shared underprediction is `sll(in0,addi(in1,-92))`: 179 measured packed cells versus 160.6533 from the original control. The original/targeted fitting population has only four exact left-shift-with-offset shapes: offsets −1, −11, −8 and 2, labeled 163, 163, 160 and 161 cells respectively. Arithmetic right shift with offset3 has 162 cells; logical right shifts at −32 and 0 have 158.

A four-circuit diagnostic checks offsets **−92, 4, 36, −28**, which share the same low five bits. Z3 4.15.4 proves the two-input 32-bit expressions equivalent to the −92 expression (unsatisfiable output inequality, 5-second solver limit). All four freshly synthesized/packed variants measure **179 cells**, reproducing the original application label. All 1,424 sampled source-RTL checks pass. These are equivalent variants of consumed evidence, not four independent validation examples.

**All 217 selected features are already identical across these variants.** Consequently the deterministic forest receives the same vector and cannot change its prediction merely by rewriting −92 as 4. Canonicalizing this offset would not repair this miss. The evidence instead supports investigating missing coverage for this low-five-bit offset and checking historical-label consistency before adding data. It does not establish that every semantically equivalent RTL expression has identical mapped cost.

[Symbolic checks and formulas](plan.json), [measured outcomes](outcome.json), [feature-invariance result](features.json). Four single-worker target syntheses/pack jobs, existing feature extraction, no model fits. Archived logs and netlists agree with the four packed labels. No inference/runtime changes or model promotion.
