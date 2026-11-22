# Does changing the first build pay off outside optimized CRC32?

On the original measured shortlist, switching the frozen base217 selector from retired-instruction savings to cycle savings **changed ten request sequences and improved zero verified endpoints**. Both policies reached the oracle in 28 of 32 one-build scenarios and all 32 three-build scenarios. The four caps reuse outcomes from seven measured programs and one empty shortlist. [All 64 decisions and per-candidate outcomes](base217-cycle-first-shortlist.json)

| Program | Change in requests at the same area and build allowance |
|---|---|
| AHA-Mont64 | Same requests at each cap. |
| CRC32, original firmware | Same requests. Both area-screened policies select the +624 LUT4 constant multiply first at +750 and reach 1.4388×. |
| EDN | Second and third positions exchange at each cap. Both three-build sets give the same result. |
| Huffbench | Same requests at each cap. |
| Matmult-int | Empty pool, no builds spent. |
| Nettle-AES | Second and third positions exchange at each cap. Both three-build sets give the same result. |
| Nettle-SHA256 | Same requests at each cap. |
| WikiSort | At +750, cycle-first picks the multiply first and retired-first picks the stack adjustment. The order also changes at three builds. Both fall back to stock at one build and reach 1.0023× within three. |

For WikiSort the cycle model correctly predicted **82,000 saved cycles** for the multiply and **19,793** for the stack adjustment. The two candidates routed at 60.35 and 60.43 MHz against 61.48 MHz for stock. Their individual timing-adjusted scores were 0.9934× and 0.9857× respectively. Better cycle ranking helped select a faster core but left the verified feasible endpoint at 1.0×. Both candidates occur in the frozen fitting set. [Per-program audit](base217-cycle-first-shortlist.json)

## Sensitivity to routing seeds

The strongest original CRC32 result survives seed variation. At +750 and one build, the area-screened policy beat unscreened frequency by 0.3814× under the published ten-seed score. It won on each individual matched seed and all 252 subsets of five matched seeds. The five-seed advantage ranged from 0.3649× to 0.4185×. At +100, +250 and +500 the same two CRC32 candidates give a smaller published gain of 0.0087×, which reversed in 30 of 252 subsets. Changing only the order inside the area-screened policy had no effect on these CRC32 choices.

On WikiSort at +750 with one build, the two area-screened policies tied under the ten-seed rule. Among five-seed subsets, cycle-first won 99, tied 134 and lost 19. In the other 63 program–cap–allowance rows, both policies requested the same set of cores; any shared seed subset therefore yields identical endpoints. Each subset uses the same seed indices for baseline and candidate, takes their separate median clocks and clamps the ratio at one. The subsets overlap and measure sensitivity within the archive. The ten-seed rule remains the primary endpoint. [Matched seed inputs and comparisons](paired-policy-seeds.json)

## Transfer of the CRC32 compiler change

Compiling WikiSort and its support library together at the same optimization level reduced original stock cycles by 13,602, or 0.197%. All nine sorting inputs and outputs, comparison sequences and generated seeds matched. The previously verified stack edit alone was still 105,156 cycles faster. The compiler inlined the generator in five callbacks but rebuilt its constant on each call. None qualified for CRC32's loop-invariant replacement. [WikiSort workload checks and traces](software/wikisort-joint-transfer.md)

**Keep cycle-first as an optional policy.** The original archive gives no measured endpoint advantage over the existing area-screened selector. The optimized CRC32 comparison tests a different case: a one-for-one multiply replacement with zero retired instructions saved and substantial cycle savings projected. Its two first picks and matched hardware protocol are frozen. [CRC32 experiment](software/crc32-joint-hardware-spec.json)

## Reproduce

Use the pinned model environment on one allocated CPU. These commands perform no training, feature extraction or hardware builds.

```sh
taskset -c "$cpu" "$model_py" scripts/pace-research/shortlist_base217.py --cycle-first \
  | cmp - results/cpu-node-pace/base217-cycle-first-shortlist.json
taskset -c "$cpu" python3 scripts/pace-research/paired_policy_seeds.py \
  | cmp - results/cpu-node-pace/paired-policy-seeds.json
```
