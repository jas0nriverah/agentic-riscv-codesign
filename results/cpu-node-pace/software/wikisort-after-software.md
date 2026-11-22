# WikiSort after deleting the redundant stack pair

The software-only edit reduced the verified PicoRV32 window from 6,916,129 to 6,797,371 cycles and eliminated 39,586 retired instructions. The stock control and the edited firmware matched the archived flat images and both archived counter records. A fresh max-size-five finder scan yielded 147 formulas before the edit and 146 afterward. The stock control reproduced the archived placement savings for all 147 formulas. The edited image loses the 19,793-execution `TestCompare` pair and changes one unplaceable linked-address formula as `_write+0x44` shifts by eight bytes. All 49 surviving credited memberships kept their original source coordinates and execution counts. [Stock software edit](../../selection-iterations/software/wikisort-stock-rewrite.json) · [Fresh traces and source-site joins](wikisort-after-software.json)

At +250 LUT4, before the edit both policies request `addi(addi(in0,-16),16)` first. Its 19,793 modeled cycles saved at stock clock fall below the 118,758 cycles saved by deleting it in software. Even the original image's strongest legal singleton projection, 82,000 cycles saved, would require a 0.541% clock gain to beat the verified software-only run.

| Image and +250 policy | First request | Second request | Third request |
|---|---|---|---|
| Original, frequency | Stack pair | Constant multiply | Add and clear sign bit |
| Original, integrated cycles | Stack pair | Add and clear sign bit | Clear sign bit |
| Edited, frequency | Constant multiply | Add and clear sign bit | Constant construction |
| Edited, integrated cycles | Add and clear sign bit | Clear sign bit | Add and shift |

| Edited-image candidate | Saved instructions | Modeled cycles saved | Frozen LUT4 delta | Break-even clock loss |
|---|---:|---:|---:|---:|
| `mul(in0,addi(lui(1103515648),-403))` | 4,000 | 82,000 | +300.00 | 1.20635% |
| `srli(slli(add(in0,in1),1),1)` | 4,000 | 16,000 | +74.53 | 0.23539% |
| `srli(slli(in0,1),1)` | 2,000 | 10,000 | +46.00 | 0.14712% |
| `slli(add(in0,in1),1)` | 2,000 | 6,000 | +74.53 | 0.08827% |
| `addi(lui(1103515648),-403)` | 2,000 | 2,000 | +46.00 | 0.02942% |

The frozen Base217 comparison scored all ten formulas in the edited shortlist using verified release vectors. Both models used the exact archived WikiSort correction of +46 LUT4 from 42 calibration cores after excluding WikiSort and the candidate identities.

| Edited-image cap | Resource-ridge first three | Base217 first three |
|---|---|---|
| +100, +250 | Add and clear sign bit, clear sign bit, add and shift | Same order |
| +500 | Constant multiply, add and clear sign bit, clear sign bit | Add and clear sign bit, clear sign bit, add and shift |
| +750 | Constant multiply, add and clear sign bit, clear sign bit | Same order |

At +500, ridge predicts +300 LUT4 for the multiply and requests it first. Base217 predicts +620 and leaves it out of the three-request prefix. The original-firmware hardware sweep measured +624 for that multiply and +51, +42, and +41 for the three Base217 picks. Those area measurements belong to the archived builds. Clock headroom is relative to the verified edited stock program, and the prefixes order independent singleton opportunities. [All caps and both baselines](wikisort-after-software.json) · [Original hardware sweep](../../../hw/engine/results/sweep-top10-placeable.csv)

## Reproduce

Use the cross compiler and Embench tree from the historical software check, the pinned stock observer, and the frozen model's Python environment. Set `cpu` to one allocated logical CPU. The working directory retains both raw little-endian uint32 PC traces and the binary pairs. Each image uses a single marked link to associate rewriter members with stock PCs. The script verifies both marked flat images byte for byte against their unmarked images before crediting any placement. [Stock observer](../cubic/README.md) · [Frozen model environment](../portable-inference/exact-source/README.md)

```sh
scratch=$(mktemp -d)
env -i PATH="$cross:/usr/bin:/bin" taskset -c "$cpu" timeout -k 3 120 \
  "$model_py" -B scripts/pace-research/wikisort_after_software.py \
  --cross-bin "$cross" --embench "$embench" --observer "$observer" \
  --work "$scratch/work" --with-base217 --output "$scratch/wikisort-after-software.json"
```
