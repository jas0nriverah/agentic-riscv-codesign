# Does the frozen area model change which real instruction gets built?

On the original measured shortlist, changing the cycle-aware policy's isolated-area input from resource ridge to the frozen base217 forest improved the CRC32 first build at +500 LUT4. The existing policy requested a +624 core and returned stock at 1.0000×. The forest picked a +51 instruction that reached **1.0661×**, the best feasible candidate at that cap. Both its formula and its 217 selected feature values were absent from the base fitting rows. The following scores use PicoRV32 with `ENABLE_MUL=1, ENABLE_DIV=1, ENABLE_FAST_MUL=0` and the repository's ten-seed rate adjustment. [Recorded attempts, verified outcomes and training overlap](base217-shortlist.json)

| Program | Best verified result found by base217 in one / three builds | What changes the decision |
|---|---:|---|
| AHA-Mont64 | 1.1198 / 1.1198 | Same at all four caps. |
| CRC32 | 1.0661 / 1.0661 up to +500; 1.4388 / 1.4388 at +750 | The +624 multiply becomes feasible at +750. Frequency reaches it on its second attempt in the three-build trial. |
| EDN | 1.0060 / 1.0060 | At +100 the resource predictor puts the actual +93 winner over cap and finds 1.0000 / 1.0050. The forest and frequency both find the winner on attempt one. |
| Huffbench | 1.0037 / 1.0037 | Same at all four caps. |
| Matmult-int | 1.0000 / 1.0000 | Empty shortlist. Every policy spends zero builds and keeps stock. |
| Nettle-AES | 1.1063 / 1.1063 | The forest puts two +94 candidates just over +100 at +100.5 predicted. The better first build remains available. |
| Nettle-SHA256 | 1.0285 / 1.0285 | This archive uses the earlier five-operation finder and archived stock clock. |
| WikiSort | 1.0000 / 1.0023 | At +100 the resource predictor finds 1.0023 on its first attempt. The forest misses this gain on the first build at every cap. |

There are eight programs and four integrated caps (+100, +250, +500 and +750 LUT4). In the 32 program–cap scenarios, base217 reaches the shortlist oracle in **28 on the first build and 32 within three**. Frequency reaches it in **24 and 29**; resource ridge reaches it in **27 and 31**. Four scenarios have an empty pool and contribute trivial ties to all totals. The counts reuse the same hardware evidence across caps. The full model-input comparison recorded zero over-cap attempts for base217 at either allowance. [Every base217 decision](base217-shortlist.json) · [Comparator decisions and measured shortlist](../pace-cycle-selection/decisions.json)

The replay uses the same candidate pool, public placement counts, cycle tie-break and training-fold integration offset. Each fold excludes the target program and every one of its formula/build identities. The policy orders separate singleton build requests before target outcomes are opened, spending an opportunity even when a build is infeasible. Only the oracle sees every measurement. These outcomes use the original placements. The newly recovered CRC32 multiply-and-shift has separate software execution evidence. [Replay implementation](../../scripts/pace-research/shortlist_base217.py) · [Comparison on the recovered CRC32 placements](retained-crc32.md)

The frozen cache covered 69/70 memberships, representing 59/60 distinct cores. The one missing point was an AES lookup expression. Among the cached memberships, 53/69 matched a fitting formula, and 56/69 matched a selected-217 fitting vector. Holding out the integration offset leaves this exposure in the isolated-area model. Use its ranking as an optional comparison until it wins on a genuinely unused workload. The selected shortlist cannot establish the frequency of wins in the full 348-entry inventory.

Run the following from the repository root using the pinned model environment and one allocated CPU. The script reads archived features, frozen weights and historical hardware results. It performs zero fits, native descriptor extractions or integrated builds. [Model environment and cache verification](portable-inference/exact-source/README.md)

```sh
taskset -c "$cpu" "$model_py" scripts/pace-research/shortlist_base217.py \
  | cmp - results/cpu-node-pace/base217-shortlist.json
```
