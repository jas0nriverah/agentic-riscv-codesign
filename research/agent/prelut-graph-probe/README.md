# Port-aware pre-LUT graph features

The extractor preserves cell types and parameters, constants, directed input connections, port bit positions and primary output wiring. Two neighborhood-refinement rounds produce fixed hashed histograms:256 bins for each of four stages,1,024 features total. Internal cell names, numeric net identifiers and source-path attributes are excluded.

| Consumed diagnostic | Result |
|---|---:|
| Circuits | 16 |
| Previously colliding pair: differing feature coordinates | 14 |
| Equal vectors with unequal packed targets | 0 |
| Extraction from existing netlists | 0.0153seconds |
| Additional fits / target measurements | 0 / 0 |

This removes the observed cell-count collision; it does not prove general identifiability, accuracy, or suitability for small-data training. Hash collisions and limited graph depth remain possible. The1,024-dimensional representation is large relative to this panel; any feature reduction or model selection must be confined to development folds. The earlier6.50seconds of partial synthesis is additional extraction cost, not included in the graph-transform timing.

Five tests check net/cell renaming invariance, constant and output-wiring sensitivity, unknown port schemas, undriven nets and multiple drivers. Missing directions are supported only for the known carry-wrapper schema from the installed Yosys `ice40/abc9_model.v`; other unknown cells fail explicitly.

The first diagnostic invocation exposed missing wrapper direction metadata and produced no valid result. After adding the explicit schema, the complete16-circuit probe succeeded. Target labels are consulted only after feature extraction to audit collisions; no target count is an input feature.

Next: compare development-only models with and without these graph descriptors using grouped evaluation, then freeze the chosen candidate for fresh circuits. Retain subgroup, tail and cap32/64/128 error gates. This remains a partial-synthesis-assisted approach, not synthesis-free inference.

```sh
.venv/bin/python research/agent/prelut_graph_probe.py
PYTHONPATH=research/agent .venv/bin/python -m unittest research/agent/test_prelut_graph_features.py
```
