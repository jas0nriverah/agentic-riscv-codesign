# Fresh broad-constant test of the carry-prefix model

**Rejected under the full gate.** The frozen bit-feature expert improves pooled error and removes cap64 false acceptances, but worsens the left-shift subgroup and worst overprediction.

| Fresh16-circuit endpoint | Coverage forest | Bit-feature expert |
|---|---:|---:|
| Packed-cell MAE | 1.62417 | 0.56250 |
| Worst underprediction | 4.74333 | 0 |
| Worst overprediction | 1.74000 | 2.00000 |
| Left-shift subgroup MAE | 0.62000 | 1.25000 |
| Cap64 false acceptances | 4 | 0 |
| Cap32 false rejections | 1 | 1 |

The original1937-row forest has MAE7.91146 and five cap64 false acceptances. The coverage forest and bit expert comparisons remain separate; no gain against the weaker original overrides the stronger-reference regression.

Six expert predictions differ from measurements. For left-shift1, even constants−128,256 and536870912 are overpredicted by one cell. Constant1073741823 (30 trailing ones) is overpredicted by two cells in direct, left-shift and XOR forms. The right-shift subgroup is exact. These failures show that the earlier five-coefficient relation does not cover every constant admitted by its predicate; carry-prefix structure alone is incomplete for this fixed mapping flow.

All16 circuits were absent from recorded normalized history. The four constants were prescribed across all four supported forms before predictions, including negative/positive even, high-bit and long trailing-one stress cases. No replacement after observing predictions or labels. Plan committed at03f298e8; all forest and expert predictions at0382310b before labels. The expert coefficients and implementation are byte-pinned; no linear refit. Two deterministic forest refits reproduce every consumed prediction panel exactly.

One worker,16 new synthesis/pack measurements,5,696 sampled RTL comparisons. `audit.json` verifies frozen sources, packed netlists/log counts, aggregate/subgroup/budget metrics; `contract-gate.json` additionally rejects the worse overprediction tail. Existing experiments remain intact. These labels are now consumed development evidence, not reusable independent validation after changing the rule.

Next: investigate effective constants after shifting and carry/LUT packing at long carry-prefix limits. Preserve observed budget gains while testing any revised feature/model on another frozen fresh set. No model promotion or universal cell-cost law is established.
