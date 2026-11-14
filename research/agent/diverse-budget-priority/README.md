# Structural diversity in boundary-priority selection

An optional diversity rule allocates at most one of four measurement slots to each constant-preserving structural symmetry class. It avoids selecting both QOI operand-order variants, but does not improve the consumed replay.

| Sample | Plain boundary error capture | Diverse boundary error capture |
|---|---:|---:|
| QOI | 3.65333 | 2.40667 |
| jsmn | 5.72667 | 5.72667 |
| heatshrink | 1.98333 | 1.98333 |

Plain QOI selection catches three cap-specific false acceptances across two symmetry classes; diverse selection catches two across those same two classes. The newly selected class adds no detected budget mistake. Unselected errors remain unverified: the rule never propagates a measured label to another formula. No accuracy improvement or measurement-saving claim follows.

Grouping preserves literal constants, noncommutative operand direction and input sharing. It sorts children only for commutative add/mul/and/or/xor and allows consistent input renaming. This is more restrictive than the earlier constant-masked support inventory, but still does not certify identical mapped or packed hardware cost. If fewer classes than requested exist, the output explicitly reports an underfilled budget rather than quietly selecting duplicates.

Eight tests pass across boundary priority and diversity, covering constants, input sharing, direction, order invariance, underfilled budgets, invalid inputs and retained unselected errors. These are previously consumed application samples; no model fits, synthesis or label propagation occur. The default selector remains unchanged.

Next evaluation should use fresh application candidates, fixed measurement budgets, and both circuit-level and symmetry-class accounting. Diversity is a design constraint to test, not a proven acquisition improvement.
