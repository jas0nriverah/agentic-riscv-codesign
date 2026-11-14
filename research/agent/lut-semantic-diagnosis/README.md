# Large-shift error diagnosis

**Two issues coexist: raw LUT counts include wire-equivalent cells, and the fitted linear intercept is large for tiny circuits.** No model improvement or correction is claimed yet.

| Boundary case | Measured cells | Prediction | Wire-equivalent LUTs | Raw LUT linear contribution | Linear intercept |
|---|---:|---:|---:|---:|---:|
| Shift30, constant −2147483648 | 4 | 14.321489 | 31 | 2.342990 | 8.497381 |
| Shift31, constant −2147483648 | 3 | 11.574433 | 32 | 2.418571 | 8.497381 |

The corresponding linear predictions are13.621026 and11.889926; residual corrections are+0.700464 and−0.315492. This decomposition shows why removing raw LUT count alone is not established as a sufficient repair. It is algebraic attribution, not a causal experiment.

## Label-free descriptor

Yosys defines the LUT operation as `Y = LUT[A]` ([official documentation](https://yosyshq.readthedocs.io/projects/yosys/en/v0.70/cell/word_logic.html)). `lut_semantics.py` enumerates its local truth function after substituting literal constant pins and respecting repeated net identities. It classifies each cell as constant, wire, inverter or remaining logic; it does not propagate constraints through the graph or predict packing.

The candidate eight-feature representation retains existing gate counts, adds LUT inversions to the NOT count, replaces the raw LUT count with the nontrivial-LUT count and omits constant/wire LUTs. This is a feature hypothesis, not a physical area formula. Existing trained weights must not be fed the changed representation.

## Reconstructed data

| Cohort | Rows | Changed feature vectors | Constant / wire / inverter / other LUTs |
|---|---:|---:|---|
| Original training data | 96 | 80 | 7 / 486 / 67 / 0 |
| Synthetic addition validation, now consumed | 16 | 16 | 0 / 12 / 4 / 0 |
| LZ4 validation, now consumed | 6 | 4 | 0 / 2 / 2 / 0 |
| Boundary stress, now consumed | 16 | 15 | 0 / 73 / 4 / 0 |

No nontrivial LUTs occur in these archived partial netlists under this local classifier. That observation is specific to this extraction stage and corpus, not a claim about arbitrary designs.

`build_lut_semantic_corpus.py` reconstructs134 feature rows from archived netlists, checks formula/RTL identity and exact original feature replay, and preserves all source hashes. Sixteen reused original netlists are traced to their original mapping archive, which stores their RTL; an initial missing-member check led to this explicit archive mapping. Zero synthesis jobs, labels or fits. `analyze_add_boundary_components.py` verifies the algebraic replay of all16 boundary linear predictions.

Seven tests cover LUT bit ordering, constants, repeated pins, inversion, nontrivial functions, net renaming and unknown-value rejection. Next: a fixed two-fit semantic-feature ablation on the same96 training rows, with consumed accuracy/subgroup/tail/budget checks, followed by fresh validation only if the revision warrants it. Keep the original positive and negative results intact.
