# CRC32 build selection after recovering a hot multiply

A placement change moved a five-operation expression in Embench CRC32 from zero usable sites to the first requested build at +750 integrated LUT4. Both the placement-aware frequency baseline and the cycle-aware selector pick it. Spike verified the program result (11,433) and every custom write. The timed window retired **696,320 fewer instructions**. Candidate PicoRV32 cycles and the resulting timing-adjusted score still need a matched measurement. CRC32 supplied past measurements and is a development replication. [Stock and archive](retained-crc32.json) · [Functional execution](retained-crc32-execution.json) · [Proposed matched experiment](crc32-next.json)

## What changed in the program

The original placement checks rejected two overlapping expressions in `rand_beebs`. The earlier position occurs before register a5 receives the addend 12,345. At the final position the original multiply had already overwritten a0, which held the seed. Removing that multiply leaves the seed in a0 while preserving the later definition of a5. The new optional check establishes that deleting the intermediate operations preserves the original input values at the final operation. All members of both expressions ran 174,080 times in the measured stock region. Each candidate runs alone. All 17 candidates’ marked stock images reproduced the reference hash. The default placer reproduced every candidate’s archived executed-site count and instruction-saving estimate. [Source-level check](../../scripts/pace-research/crc32_retained_placement.py) · [17-candidate placement and ordering](retained-crc32-rank.json)

| Singleton | Historical integrated delta | Historical median MHz | CRC32 cycles with indicated firmware | Timing-adjusted speedup |
|---|---:|---:|---:|---:|
| Stock | +0 | 61.48 | 22,461,391 measured | 1.0000× |
| Existing multiply, `8157fa297620` | +624 | 60.35 | 15,324,111 measured | **1.4388× measured** |
| Multiply, add and shift, `05553fcb3faf` | +653 | 58.52 | 13,931,471 projected | **1.5347× projected** |
| Multiply and add, `6b4e8e1755a7` | +690 | 60.70 | 14,801,871 projected | 1.4982× projected |

All figures use provisional PicoRV32 with `ENABLE_MUL=1`, `ENABLE_DIV=1`, `ENABLE_FAST_MUL=0`, iterative shifts and a registered PCPI response one cycle after acceptance and five CPU cycles per custom instruction. The old hardware reports for the last two cores used firmware with zero custom placements and measured stock cycles. The last two scores combine the existing instruction cycle model with the archived clocks, capping the clock ratio at one. The leading projection exceeds the verified reference by 0.0959×. Clock degradation reduced the original reference from 1.4658× cycle-only to 1.4388× and reduces the new 1.6123× stock-clock projection to 1.5347×. The measured Spike retirement counts for this candidate were 3,831,152 → 3,134,832 using the difference between counter reads. The trace verified 175,104 register writes, including 1,024 during warmup. [Clock and cycle provenance](retained-crc32.json) · [Benchmark trace checks](retained-crc32-execution.json)

## What a pre-build area prediction changes

The archive’s frozen resource predictor lacks a point for the five-operation candidate. In the published cycle-aware policy, a missing point contributes zero predicted overshoot. That sends this candidate to the front of the queue at all four caps. Sixteen of the 17 CRC32 formulas already had exact cached descriptor vectors for the frozen base217 model. Running generic Yosys feature extraction on the one missing formula and evaluating the frozen model produced **604.85 predicted isolated LUT4**. The existing program-held-out calibration added 46 LUT4, giving **+650.85 predicted integrated LUT4**. The median offset used 48 cores, excluding CRC32 and its formula identities. The historical measured integrated delta of +653 was opened separately from the ranking. No labels or model fits were added. [Predictions, fitting overlap and three-request prefixes](retained-crc32-mixed-rank.json)

| Integrated cap | Frequency with new placement | Cycle-aware, archived area points | Cycle-aware, frozen base217 with completed points |
|---|---|---|---|
| +100 | 1, 2, 6 | 1, 3, 6 | **3, 6, 5** |
| +250 | 1, 2, 6 | 1, 3, 6 | **3, 6, 5** |
| +500 | 1, 2, 6 | 1, 2, 4 | **3, 6, 5** |
| +750 | 1, 2, 6 | 1, 2, 4 | **1, 2, 4** |

Numbers identify candidates in the original CRC32 inventory. Each first number is the one-build decision. For each policy the whole row is its three-build prefix of distinct singletons. Candidates 1 and 2 are the overlapping new expressions above, 4 is the verified +624 multiply, 3 adds two inputs and clears the high bit, 6 adds a scaled byte offset, and 5 computes a scaled XOR-table index. Candidates 3, 6 and 5 measured +51, +76 and +40 LUT4 in the archive. Candidate 3 measured **1.0661×** with the original firmware, and its placement was unchanged. Comparing base217 cache-only with base217 plus the one cold score reproduces the low-cap first-pick change without switching model weights. The new score prevents a first request whose historical integrated area exceeded all three lower caps. The +750 first request stays the same across all three policies. [Formula identities and original rankings](retained-crc32-rank.json) · [Same-model ablation](retained-crc32-mixed-rank.json) · [Historical measured shortlist](../../hw/engine/results/sweep-top10-placeable.csv)

The five-operation formula had no exact formula or descriptor match in base217’s fitting rows. Ten of the 17 formulas matched both a formula and a descriptor in the fitting rows, including the historical reference and the four-operation alternative (index 205). Candidate 3, the low-cap first request, had neither exact match. The cold Linux descriptor has no exact release-vector comparator, and the additive conversion supplies no integrated prediction interval. A close estimate on one circuit cannot establish error bounds for unseen circuits. This case supports spending feature-extraction time on real, executed candidates with missing estimates ahead of a broad synthetic inference run. The next hardware decision is whether the compiler improvement beats the matched +624 reference on this program at +750 LUT4. [Frozen hardware comparison](crc32-next.json)

## Reproduce on an allocated CPU

Use the Python, Spike source/build, cross-toolchain, Embench and device-tree compiler paths from the Cubic instructions. Set `observer` to the stock PicoRV32 retirement observer and `cad` to the pinned exact-source Linux Yosys installation. Mixed inference requires the model’s Python dependencies. The regular pre-build rank command can then read the ordered request and its raw inference receipt using standard Python. [Ranking options](../../hw/README.md) Use a private scratch directory for the extension and temporary results. [Tool versions](setup/tools.json) · [Stock observer build](cubic/README.md) · [Spike build and environment](cubic/source-rewrite.md) · [Model environment](portable-inference/README.md)

```bash
prefix="$toolchain/bin/riscv-none-elf-"
stock=(--prefix "$prefix" --embench "$embench" --observer "$observer")
env -i PATH="$toolchain/bin:/usr/bin:/bin" taskset -c "$cpu" timeout 120 "$py" \
  scripts/pace-research/crc32_retained_rank.py "${stock[@]}" --output "$work/rank.json"
cmp "$work/rank.json" results/cpu-node-pace/retained-crc32-rank.json
env -i PATH="$toolchain/bin:/usr/bin:/bin" taskset -c "$cpu" timeout 120 "$py" \
  scripts/pace-research/crc32_retained_placement.py "${stock[@]}" > "$work/placement.json"
taskset -c "$cpu" timeout 60 g++ -std=c++20 -O2 -shared -fPIC \
  -iquote "$spike_build" -iquote "$spike_src/riscv" -iquote "$spike_src" \
  -iquote "$spike_src/softfloat" -iquote "$spike_src/disasm" \
  scripts/pace-research/crc32_lcg_spike.cc -o "$work/crc32_lcg.so"
env -i PATH="$toolchain/bin:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout 180 "$py" scripts/pace-research/crc32_retained_placement.py \
  "${stock[@]}" --spike "$spike_build/spike" --extension "$work/crc32_lcg.so" > "$work/spike.json"
taskset -c "$cpu" timeout 175 "$model_py" scripts/pace-research/crc32_mixed_rank.py \
  --cad "$cad" > "$work/mixed.json"
cmp "$work/mixed.json" results/cpu-node-pace/retained-crc32-mixed-rank.json
```

The 17-candidate model command reproduced its complete result in **7.22 seconds elapsed and 6.88 seconds of worker CPU time** on CPU 9 of PACE job 7241215. The CPU node performed cross-compilation, stock RTL simulation, Spike trace verification and generic descriptor extraction. The command ran within the existing allocation and added zero queue time. This iteration spent zero integrated FPGA builds. The targeted regression suite passed 155 tests and 16 subtests. The regular ranking command reproduced the +500 and +750 three-candidate prefixes using the optional mixed-model input. [Test command and CPU times](retained-validation.json) · [Allocation](allocation.json)
