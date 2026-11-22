# CRC32 reached 1.4169× on the stock CPU

The later simulator transfer measured both choices on the optimized joint firmware. The +624 LUT4 multiplier reached 1.5945× versus optimized stock under the archived clock convention; the +76 address calculation reached 1.0833×. [Controls and new cycles](../optimized-transfer/crc32.md)

The pinned GCC compiler reduced Embench CRC32 from 22,461,391 to **15,852,102 measured PicoRV32 cycles** when its pseudo-random input generator and its caller were compiled together. The change uses **zero extra LUT4**. Both images passed the benchmark verifier, performed every one of the 174,080 timed multiplications, and read the same 174,080 CRC table indices in the same order. An independent implementation generated the reference sequence and checksum 11,433. This is a software baseline on an archived development workload. [Paths, sources and measured counters](crc32-joint.json)

| CRC32 firmware | PicoRV32 cycles | Retired instructions | Stock-clock gain |
|---|---:|---:|---:|
| Original separate translation units | 22,461,391 | 3,831,152 | 1.0000× |
| Same source compiled in one translation unit | 15,852,102 | 2,266,125 | **1.4169×** |

PicoRV32 used sequential multiplication (`ENABLE_MUL=1, ENABLE_DIV=1, ENABLE_FAST_MUL=0`) and iterative shifts. Both runs used the same stock simulation executable and clock. Spike independently agreed on the retirement counts. The original stock flat binary reproduced the archive hash, and each Spike binary differed from its hardware-mode twin in the single startup instruction at byte 8. The source change consists only of two includes in the new compilation unit. The compiler and `-O2` flags are unchanged. The unmodified CPU with the original firmware remains the 1.0× reference for the earlier hardware experiments.

The best measured custom instruction on the **original firmware** was the cycle-aware policy’s first CRC32 pick at +750 LUT4, yielding **1.4388×** at +624 LUT4. Its archived timing-adjusted advantage over the new zero-LUT software option is only **1.54%** on the common original-performance scale. A new hardware comparison should use the faster software baseline. [Original hardware measurements](../../pace-cycle-selection/README.md)

## Why this changes the hardware search

GCC now loads the multiplier 1,103,515,245, the addend 12,345 and the 31-bit mask in the loop preheader. The compiled multiply still runs 174,080 times at `0x80000260`, but the two-operand search can no longer see its constant as an immediate inside the loop. Repeating the standard search up to five instructions and checking placements on the new binary produced **10 formulas, nine with executed sites**. Every marked link matched the new stock image byte for byte. No multiply appeared in the resulting inventory. [Exact functions, dynamic counts and member PCs](crc32-joint-placement.json)

Across +100, +250, +500 and +750 LUT4, frequency and the resource-based cycle-aware policy now both choose `add(in0,slli(andi(in1,255),2))` first. Its three-operation address calculation occurs 174,080 times and projects 1,218,560 cycles saved, giving **1.0833× incremental** at unchanged clock. This is a model estimate; candidate cycles and routed clock on the new firmware remain unmeasured. Its resource-based integrated estimate is +76.31 LUT4. The separate frozen forest predicts 30 isolated LUT4, or +76 with the same held-out +46 integration correction. Nine of ten formulas have cached release descriptors. The single missing vector is for an expression with zero placed sites. The new `mixed-request` command filters before inference. A second native scoring run on its nine requests reproduced every retained prediction and descriptor hash from the ten-request run, with zero cold extractions. It used 5.84 seconds wall and 5.53 worker CPU seconds. [Frozen descriptors and prediction provenance](crc32-joint-model.json)

The higher-value hardware question is whether the proven preheader constant lets ISAForge replace the single slow multiply with the existing +624 multiplier core. Retired instructions saved would be zero because the replacement is one for one. With these stock counts the 40-cycle scalar versus five-cycle custom cost model projects 6,092,800 fewer cycles, almost five times the cycle savings of the first request above. A subsequent static check and paired Spike runs verified this replacement. Cycle-first selection now requests it at +750 LUT4. Hardware cycles and clock measurements on this firmware are pending. [One-word replacement and frozen comparison](crc32-invariant-multiply.md)

## Reproduce

Use the pinned toolchain, Embench checkout, device-tree compiler, Spike and stock observer from the original CRC32 study. Run on one allocated CPU with node-local temporary storage. Set `work` to an existing private scratch directory. The optional firmware output is a usable stock-core flat binary. Ranking can also consume the emitted placement CSV. [Compiler, simulator and environment](../retained-crc32.md)

```bash
env -i PATH="$toolchain/bin:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout -k 4 145 "$py" scripts/pace-research/crc32_software_baseline.py \
  --prefix "$toolchain/bin/riscv-none-elf-" --embench "$embench" --observer "$observer" \
  --spike "$spike_build/spike" --rank-output "$work/rank.json" \
  --firmware-output "$work/joint.bin" --placement-output "$work/placement.csv" > "$work/measurements.json"
cmp "$work/measurements.json" results/cpu-node-pace/software/crc32-joint.json
cmp "$work/rank.json" results/cpu-node-pace/software/crc32-joint-placement.json
"$py" scripts/replay_cycle_selection.py mixed-request --placement "$work/placement.csv" \
  --program crc32 --output "$work/eligible.json"
taskset -c "$cpu" timeout 120 "$model_py" scripts/pace-research/exact_source_sha.py \
  --candidates "$work/eligible.json" --cad "$exact_source_install" > "$work/eligible-points.json"
```

The original paired software run took 36.79 s elapsed and 36.35 worker CPU seconds on CPU 9 of allocation 7241215. A repeat with candidate discovery and verified firmware export gave the same measurement receipt in 37.80 s elapsed and 37.46 worker CPU seconds. Both ran inside the existing allocation with zero extra queue time and zero custom-core builds.

## Authenticate the simulator ELF files

Add the following flags to the stock reproduction command to export both hardware-startup ELFs.

```bash
--firmware-elf-output "$work/stock.elf" \
--candidate-formula 'add(in0,slli(andi(in1,255),2))' \
--candidate-elf-output "$work/frequency.elf"
```

The invariant-multiply reproduction writes `core-custom.elf` to its working directory. Use the three hardware-startup ELFs and the hash-named flat images from the frozen hardware specification to reproduce the symbol receipt.

```bash
taskset -c "$cpu" "$py" scripts/pace-research/crc32_firmware_preflight.py symbols \
  --prefix "$toolchain/bin/riscv-none-elf-" --stock-elf "$work/stock.elf" \
  --frequency-elf "$work/frequency.elf" --cycle-first-elf "$multiply_work/core-custom.elf" \
  > "$work/symbols.json"
```

This verifies the flat bytes and obtains `tohost`, `instret_start`, and `instret_stop` through `nm`. It copies the authenticated ELFs to `generated/pace-tools/crc32-joint-firmware/<flat-sha256>.elf`. [Symbol and image receipt](crc32-sim-symbols.json)

## Frequency firmware check in Spike

The frequency candidate passed the benchmark verifier with checksum 11,433 and produced exactly the same 174,080 ordered timed table indices as joint stock. The log checker verified each custom destination against its pre-instruction operands, covering 174,080 timed executions and 1,024 warmup executions. The timed program retired 1,917,965 instructions, a reduction of 348,160 from joint stock. These are functional results from Spike. [Frequency execution receipt](crc32-frequency-execution.json)

```bash
taskset -c "$cpu" g++ -std=c++20 -O2 -shared -fPIC \
  -iquote "$spike_build" -iquote "$spike_src/riscv" -iquote "$spike_src" \
  -iquote "$spike_src/softfloat" -iquote "$spike_src/disasm" \
  scripts/pace-research/crc32_frequency_spike.cc -o "$work/frequency.so"
env -i PATH="$toolchain/bin:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout -k 5 155 "$py" scripts/pace-research/crc32_firmware_preflight.py frequency \
  --prefix "$toolchain/bin/riscv-none-elf-" --frequency-elf "$work/frequency.elf" \
  --spike "$spike_build/spike" --extension "$work/frequency.so" > "$work/frequency-execution.json"
```
