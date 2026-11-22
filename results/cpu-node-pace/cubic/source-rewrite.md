# Executed custom instructions inside Cubic’s floating-point library

ISAForge recovered eight Cubic sites that its application-only assembly pass could not reach. Compiling GCC 15.2.0’s soft-float source with the pinned xPack compiler reproduced all 1,972 bytes of the packaged `__muldf3` instruction section. Replacing that member in a scratch copy of `libgcc.a` with the rewriter’s labeled assembly reproduced the complete stock PicoRV32 flat image by hash. Each of the sixteen original member labels resolved to its previously identified linked PC. The same rewriter emitted eight singleton instructions for `srli(slli(in0,16),16)`, which returns the low 16 bits of its input. [GCC source](https://github.com/gcc-mirror/gcc/blob/5115c7e447fc07457443df874bf57840e8316d5f/libgcc/soft-fp/muldf3.c) · [Object and linked-PC identity](library-object-identity.json) · [Rebuild and execution receipt](source-execution.json)

| Cubic timed window | Stock | Rewritten library |
|---|---:|---:|
| Retired instructions, excluding the two counter reads | 6,605,927 | 6,527,207 |
| Executions of the eight emitted custom instructions | 0 | 78,720 |
| Benchmark output verifier | Passed | Passed |

Each new instruction executed 9,840 times. Spike executed the emitted custom encoding using a functional extension for this singleton. An independent pass over its commit log checked each destination register against the low 16 bits of the pre-instruction source register. The retired-instruction reduction of 78,720 exactly matched the dynamic replacements. A smoke program exercised aliased registers, an `x0` source and an `x0` destination. The first smoke model required the canonical zero second source register emitted by the rewriter. Comparison with the engine RTL showed that hardware ignores this field. The corrected extension accepts a nonzero second register, ignores its value and traps an incorrect function code. The hardware-mode stock image matched the existing reference; Spike used its usual four-byte startup change. [Functional model](../../../scripts/pace-research/cubic_low16_spike.cc) · [Trace and source checks](../../../scripts/pace-research/cubic_source_rewrite.py)

**Build decision.** Under the provisional PicoRV32 configuration with iterative shifts, sequential multiplication (`ENABLE_MUL=1, ENABLE_FAST_MUL=0`), division and the five-cycle PCPI interface, these placements project 865,920 cycles saved out of 45,093,132. That gives 1.01958× at stock clock and requires retention of 98.080% of stock Fmax to beat stock. The archived EDN core for this exact formula used +49 LUT4 and retained 95.527% of its stock clock. Transferring that ratio as a sensitivity check gives 0.97397× on Cubic. Cubic’s candidate cycles, LUT delta and Fmax remain unmeasured. The placement result alone does not justify a Cubic hardware build. [Sensitivity calculation](library-object-identity.md)

Replaying the stock selector with the application and this library member raises the number of candidates with an executed placement from one to **25 of 195**. It credits 48 of the 55 candidate memberships in `__muldf3`. The original register-liveness rules exclude seven. Frequency and the cycle-aware policy both choose the low-16 instruction first at +250 LUT4. The next two singletons project 432,960 and 354,240 cycles saved. Their break-even clock losses are only 0.96% and 0.79%. [All selection decisions and rejected sites](source-rank.json)

The stock opportunity calculation covers all 195 local formulas. Even granting full placement for each distinct candidate in turn, the low-16 function leads on both retired instructions and estimated cycles. It also leads when restricting each formula to one linked symbol. Of 874 distinct instruction PCs in library memberships, 236 are shared by different formulas. Summing single-instruction projections would double-count shared instructions. [All candidates, frozen area points and symbol coverage](library-opportunity.json)

## A placement rule that changes the first build request

The existing rewriter could reject a fusion when an intermediate instruction overwrote an input register before the final instruction. In seven Cubic matches, the fusion itself removes that overwrite. With `RETAINED_INPUT_ROOT=1`, after the original placement checks fail the rewriter also checks which surviving write supplies each input at the final instruction. It accepts the placement only when both original values still reach it and the intermediate registers are safe to remove.

Replaying all 195 candidates with this rule recovered **all seven rejected memberships** inside `__muldf3`. The other 48 accepted placements remained. At +250 LUT4 the number of formulas with an executed placement rose from 25 to 28. Combining the published area points with the stock trace now gives two different first requests.

| First request | Executed custom sites | Dynamic custom instructions | Verified retired reduction | Modeled PicoRV32 cycles saved | Predicted integrated LUT4 delta |
|---|---:|---:|---:|---:|---:|
| Frequency · add the low 16 bits of the second input to the first | 4 | 39,360 | 78,720 | 551,040 | +76.80 |
| Cycle-aware · extract the low 16 bits | 8 | 78,720 | 78,720 | 865,920 | +45.00 |

The addition originally had two legal sites. The new rule admitted two more. Each of the four executed 9,840 times. A second whole-program Spike run checked every destination against the 32-bit modular sum and passed Cubic’s output verifier. Both first choices removed the same number of instructions. The cycle-aware pick targets more of the slow iterative shifts, giving a modeled advantage of 314,880 cycles. Frequency’s pick tolerates 1.222% clock loss and the cycle-aware pick tolerates 1.920%. The FPGA winner and the actual integrated area costs of these Cubic runs remain open. Each three-attempt policy requests both alternatives. [Decisions and recovered sites](source-rank-retained-input-root.json) · [Verified addition execution](retained-add-execution.json)

The opt-in Make products live in a separate firmware directory with the same formula-based core ID. Each retained placement CSV and staged receipt identifies the mode, and the live selector checks the mode against the history. Replaying a receipt under the other rule can assign measured cycles from the wrong firmware to an otherwise identical physical core. [Hardware runner](../../../hw/README.md)

The later stock-software transfer measured 964,320 cycles saved on these eight multiply sites by reusing one mask across the hot path. Applying the same change in the double-precision division member raised the saving to 1,133,860 cycles. [Cubic software transfer](mask-transfer.md)

## Reproduce on a CPU allocation

Use Python 3.11 and one allocated core per command. Set `toolchain` to the pinned xPack 15.2.0-1 installation, `embench` to Embench revision `0466a18e4f6b47e19598d7c6ba72916d54b68f65`, and `gcc_source` to the GCC tree at `5115c7e447fc07457443df874bf57840e8316d5f`. Only the ten source files listed in the receipt are required. Set `spike_src` and `spike_build` to the source and configured build directories for `f8a060b7bea8da6f738f193ed1b66b665978d092`. Set `dtc_bin` to the directory holding the pinned device-tree compiler, `py` to the Python executable, `cpu` to an allocated CPU and `work` to an empty scratch directory. Each path must be absolute. [Tool versions and binary hashes](../stock-shifts/qrduino-source.json)

```sh
module load boost/1.82.0-atomic
taskset -c "$cpu" timeout 60 g++ -std=c++20 -O2 -shared -fPIC \
  -iquote "$spike_build" -iquote "$spike_src/riscv" -iquote "$spike_src" \
  -iquote "$spike_src/softfloat" -iquote "$spike_src/disasm" \
  scripts/pace-research/cubic_low16_spike.cc -o "$work/low16.so"
env -i PATH="$toolchain/bin:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout -k 5 300 "$py" scripts/pace-research/cubic_source_rewrite.py \
  --gcc-source "$gcc_source" --toolchain "$toolchain" --embench "$embench" \
  --work "$work/firmware" --spike "$spike_build/spike" --extension "$work/low16.so" \
  > "$work/source-execution.json"
taskset -c "$cpu" "$py" scripts/pace-research/cubic_library_opportunity.py \
  | cmp - results/cpu-node-pace/cubic/library-opportunity.json
env -i PATH="$toolchain/bin:/usr/bin:/bin" taskset -c "$cpu" timeout -k 3 120 "$py" \
  scripts/pace-research/cubic_recovered_rank.py --assembly "$work/firmware/muldf3.s" \
  --stock-elf "$work/firmware/marked-picorv32.elf" --prefix "$toolchain/bin/riscv-none-elf-" \
  --execution-receipt "$work/source-execution.json" --output "$work/source-rank.json"
cmp "$work/source-rank.json" results/cpu-node-pace/cubic/source-rank.json
```

Compare the marked flat image hash, the site list, dynamic counts and commit-log digest with the receipt. A locally rebuilt extension may have a different executable hash. The first source preparation attempt inherited host compiler search paths and could not resolve the cross-toolchain’s `libgcc.a`. The clean environment above resolved it. The verified end-to-end firmware rebuild, Spike run and trace checks took 45.60 seconds elapsed and 44.95 seconds of process CPU time in existing free CPU allocation 7241215. This excludes toolchain provisioning and the one-time extension compile. The alternative flow has no matched machine timing for a throughput comparison. The run spent zero FPGA build opportunities.


To reproduce the additional placement test, compile `scripts/pace-research/cubic_add_low16_spike.cc` with the extension command above and name the result `add-low16.so`. Rerun the firmware command using a fresh working directory, `--retained-add-low16` and `--extension "$work/add-low16.so"`. Re-run the ranking command with `--retained-input-root`, retaining the original low-16 execution receipt for its post-ranking cross-check. Compare its output against `source-rank-retained-input-root.json`. Building the second extension, rebuilding the firmware, running Spike and checking the addition trace took 48.20 seconds elapsed and 47.50 process CPU seconds on CPU 9.
