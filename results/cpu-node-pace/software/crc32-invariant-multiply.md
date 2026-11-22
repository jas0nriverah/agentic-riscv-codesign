# CRC32 loop-invariant multiply on the existing core

The subsequent production finder independently rediscovered this operand from the linked stock ELF. On the reconstructed integrated core it saved the projected 6,092,800 cycles exactly. [Stock-to-patch reproduction and archived-clock result](../optimized-transfer/README.md)

The joint CRC32 firmware moves both instructions that create the LCG multiplier to the preheader. The linked-machine-code check proves that `a7` is set by `lui` and `addi` at `0x80000240` and `0x8000024c` to 1,103,515,245 and stays unchanged across the single backedge. The leaf's only external direct call enters before the preheader. The check authenticates the full text, including the two bounded computed dispatches in linked `memset`, and relies on conventional return-address behavior and unchanged executable memory. [Joint firmware baseline](crc32-joint.json) · [Proof and execution receipt](crc32-invariant-multiply.json)

The patch replaces the single `mul a5,a5,a7` at `0x80000260` with the existing constant-multiply slot on core `8157fa297620`. The encoding keeps `a5` as both result and variable input. The preheader, `a7`, and every other instruction remain intact. The stock and modified Spike runs passed the benchmark and agreed on all 2,280,000 commit PCs and architectural effects. The checker verified the original operands and each modular product, including 1,024 replacements during warmup and 174,080 inside the timed window. The instruction count stayed at 2,266,125.

The existing cycle model charges 40 cycles for the scalar multiply and five for the custom instruction. Crediting only one replacement per timed execution gives **6,092,800 modeled cycles saved**, or **1.6243×** at the stock clock against the measured 15,852,102-cycle joint baseline. Break-even requires retaining **61.565%** of the stock clock. The original-firmware core measured +624 LUT4. This experiment ran Spike only and leaves candidate hardware timing unmeasured. [Archived integrated core](../../../hw/engine/results/builds/8157fa297620.json)

## Which core would the selector request?

Both policies saw the same ten eligible singletons and the same stock trace. At +100, +250 and +500 LUT4, their first and three-build prefixes agree. At +750 LUT4, frequency requests the scaled-byte address add first. Its predicted integrated cost is +76 and its 348,160 eliminated retirements correspond to 1,218,560 modeled cycles. The cycle-first policy requests the constant multiply first at +620 predicted integrated LUT4. It credits zero eliminated retirements and 6,092,800 modeled cycles. The multiply has a cached frozen area prediction and an exact fitting formula at development index 781. This is a development decision using a known core. [Machine-readable decisions and model inputs](crc32-cycle-first.json)

The old core retained 60.35/61.48 of its stock clock. Applying that historical ratio to the cycle estimate gives **1.5945× projected incremental speedup over the optimized stock firmware**. The proposed head-to-head fixes +750 LUT4, one attempt per policy and ten routing seeds. A matched run will need one stock build and both candidate builds. The three firmware images have already been compiled and pinned. Two required candidate hardware scores are still pending. [Frozen comparison and firmware hashes](crc32-joint-hardware-spec.json)

## Reproduce

Use the pinned toolchain, Embench tree, Spike build and host libraries from the CRC32 setup. Set `joint` to the validated joint flat image exported by `crc32_software_baseline.py --firmware-output` and `cpu` to one allocated CPU. The proof command checks the image hash before rewriting. [CRC32 tool setup](../retained-crc32.md)

```sh
work=$(mktemp -d)
taskset -c "$cpu" timeout 60 g++ -std=c++20 -O2 -shared -fPIC \
  -iquote "$spike_build" -iquote "$spike_src/riscv" -iquote "$spike_src" \
  -iquote "$spike_src/softfloat" -iquote "$spike_src/disasm" \
  scripts/pace-research/crc32_constmul_spike.cc -o "$work/constmul.so"
env -i PATH="$cross:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout -k 3 150 /usr/bin/python3 -B scripts/pace-research/invariant_multiply.py \
  --prefix "$cross/riscv-none-elf-" --embench "$embench" --stock-image "$joint" \
  --spike "$spike_build/spike" --extension "$work/constmul.so" --work "$work/firmware" \
  > "$work/result.json"
```

The working directory retains both Spike ELFs and logs, plus the firmware linked with the PicoRV32 startup at `firmware/core-custom.bin`. The checker requires that image to match the original PicoRV32 flat image with exactly the one approved word replaced. A rebuilt extension may have a different executable hash. Compare the flat image hashes, proof and execution counts against the receipt.

To rebuild the frequency comparison firmware, add `--candidate-formula 'add(in0,slli(andi(in1,255),2))' --candidate-output "$work/frequency.bin"` to the joint software baseline command. To replay the ten-candidate selection without compiling or fitting anything, run `python scripts/pace-research/crc32_joint_cycle_first.py` and compare its JSON with `crc32-cycle-first.json`. [Joint software command](crc32-joint.md)

The final targeted CPU regression run passed **180 tests and 16 subtests**. It covered operand-proof counterexamples, retirement-window reconciliation, hidden outcome isolation, and ranking on both firmware revisions. The complete paired commit logs from Spike had SHA-256 digests `b3282ec03311d5dad17819f209d702fb7511781e26ecd64af44090ad87b087b2` (stock) and `9e070adaab0c0519edf2a756f374c77209c0a33ba4051ce60232c7fa41861464` (custom). Their instruction encodings differ at the one qualified site. The verifier independently compared their PC sequences and architectural effects.

## Matched hardware runner

All three hardware-startup ELF files round-tripped through the pinned objcopy to the frozen flat images. Their simulator marker addresses were recovered with the pinned nm. A separate frequency-pick Spike run verified the result of every one of its 174,080 timed custom writes, matched the ordered CRC table lookup stream and passed the checksum of 11,433. Its retirement reduction was 348,160. Both candidate images now have functional evidence. [ELF identities and marker addresses](crc32-sim-symbols.json) · [Frequency execution](crc32-frequency-execution.json)

The PACE preflight verified the CPU allocation, tool binaries, source revision, pin constraints, model and placement receipts, and all three ELF/flat pairs. The stock simulator, both candidate simulators, the 16 microtest targets per candidate, three netlist targets and all 30 seed targets resolved in a Make dry run. Accounting tests exercise a failed stock check, an over-cap candidate, a partial routing timeout and a complete tie-break comparison. The preflight spent zero integrated builds. [Preflight receipt](crc32-hardware-preflight.json) · [Runner](../../../scripts/pace-research/measure_crc32_joint.py)

Use the pinned GCC/Python modules, xPack `bin` and OSS CAD Suite root from the prior PACE measurement. The firmware directory defaults to the ignored, content-addressed directory named in the frozen specification. Its preparation commands are in the joint-stock report. An allocated CPU and node-local `TMPDIR` are required for the native run. [ELF preparation](crc32-joint.md)

```bash
module load gcc/12.3.0 python/3.11.9
taskset -c "$cpu" python3 scripts/pace-research/measure_crc32_joint.py preflight \
  --cad "$cad" --cross "$cross"
```

The separate `measure` mode spends the additional build allowance. It uses a fresh private build directory under `TMPDIR` and writes each completed stage to a new durable evidence directory. The exact firmware-specific simulator counters, stock compatibility, candidate microtests, integrated area and all ten seed clocks determine the outcome. After an over-cap result the runner skips routing that candidate. A partial failure retains completed evidence and marks the head-to-head inconclusive.

```bash
taskset -c "$cpu" timeout -k 4 1800 python3 scripts/pace-research/measure_crc32_joint.py measure \
  --cad "$cad" --cross "$cross" --output "$durable_new_results_directory"
```
