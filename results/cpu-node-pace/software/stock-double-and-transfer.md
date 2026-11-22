# Re-price a custom instruction against the fastest verified stock firmware

Huffbench ran **1.01367× faster with zero extra LUT4** on the unchanged PicoRV32. The best measured singleton in its original ten-entry shortlist reached 1.0037× at +76 LUT4. Replacing every executable `slli rd,rs,1` with `add rd,rs,rs` preserved firmware size, destination values and retirement counts. On this iterative-shift configuration the instructions cost five and three cycles respectively. Both software variants ran on the same retained FUSED=0 Verilator executable. [Huffbench measurement](huffbench-stock-double.json) · [Archived singletons](../../../hw/engine/results/sweep-top10-placeable.csv)

| Program | Original cycles | Optimized stock cycles | Timed replacements | Same-clock speedup | Best original singleton across the declared caps |
|---|---:|---:|---:|---:|---:|
| Huffbench | 8,638,203 | 8,521,691 | 58,256 | **1.01367×** | 1.0037× at +76 LUT4 |
| EDN | 34,849,402 | 34,823,302 | 13,050 | **1.00075×** | 1.0060× at +93 LUT4 |

The hardware used ENABLE_MUL=1, ENABLE_DIV=1, ENABLE_FAST_MUL=0 and iterative two-stage shifts. Both programs passed their benchmark verifiers. The ordered timed PC streams matched the original Spike traces and the two stock observer runs. Retired counts stayed at 2,131,016 on Huffbench and 3,466,139 on EDN. Local instruction equivalence holds for all 32-bit inputs, including aliased registers and writes to x0. The observer captures exit status, retirement, cycles and the PC sequence. It does not capture every store value. Huffbench was chosen after the transfer scan showed its projected software gain could change the comparison with hardware. Both workloads were known development workloads. [EDN measurement](edn-stock-double.json) · [Stock observer provenance](../cubic/cubic-stock-and-sites.json)

**What changed for selection.** On the original Huffbench firmware the +76 address-generation core saved 186,736 cycles, but its 60.37 MHz median clock against 61.48 MHz stock reduced its verified gain to 1.0037×. Its ten executed sites and all 46,684 executions still appear in the finder on the optimized binary. EDN's best original formula changes from a shift-based multiply by three to a pair of adds at the existing 13,050-execution site. Its ×3 subexpression formerly saved three cycles per custom execution. The faster software performs it in six cycles, leaving one modeled cycle over the five-cycle custom operation. The ordinary size-four finder exactly reproduced both original inventories before comparison. The new firmware still has 20 Huffbench and 24 EDN formulas. These are finder matches. A combined software-plus-custom score needs verified rewriting, a matched simulation, and routed clock. [Huffbench sites](huffbench-stock-double-finder.json) · [EDN sites](edn-stock-double-finder.json) · [Archived EDN ×3 build](../../../hw/engine/results/builds/eb61ac1d8e7c.json)

## Does CRC32-style constant specialization transfer?

A conservative pre-build pass checked low-word MUL operands for same-block constants in nine captured binaries. Eight had matched timing-window PC counts. On the three binaries where the pass could prove any sites (joint CRC32, EDN and Huffbench), all three sites had zero executions in the measured window. Six binaries retained unresolved control flow. The separate CRC32 leaf-loop proof still covers 174,080 executed multiplies whose constant is materialized in a preheader. EDN executed 573,417 low-word multiplies without a single timed same-block proof. This evidence favors analyzing reaching definitions across loop boundaries and dynamic operand ranges before generating more synthetic constant-multiplier circuits. It does not estimate the prevalence of loop invariants across all nine programs. [Transfer receipt](constant-operand-transfer.json) · [Verified CRC32 loop proof](crc32-invariant-multiply.md)

| Stock firmware | Executed shifts by one | Status |
|---|---:|---|
| Cubic | 103,360 | Projected 206,720 saved cycles |
| PicoJPEG | 91,176 | Projected 182,352 |
| Huffbench | 58,256 | Measured 116,512 |
| SGLIB-combined | 15,109 | Projected 30,218 |
| EDN | 13,050 | Measured 26,100 |
| WikiSort | 6,504 | Projected 13,008 |
| Joint CRC32 and Nettle-SHA256 | 0 each | Zero timed opportunities for this rewrite |
| qrduino | Unknown | Static binary only |

The audit ships the nine original linked ELFs and flat images with section and symbol verification. Four ELF digests also had independent prior pins. Eleven other historical program variants lacked a matched input. Three large Spike commit logs are represented by their authenticated digests and reduced histograms. The full raw files were checked separately on the CPU node. [Compact replay inputs](constant-operand-stock-inputs.json.xz) · [Coverage, hashes and abstentions](constant-operand-transfer.json)

A separate exact arithmetic check identified ten archived singleton cores that can implement twelve distinct nontrivial constant products when their register ports are bound to the variable or x0. Ten of these coefficients have a stock sequence using at most two ADD, SUB or SLLI instructions in the enumerated grammar. The two remaining cases are the CRC32 coefficient and −403. Each physical core retains its own integrated cost and clock. A reused formula requires a proved operand binding, a verified program placement and a protocol-compatible build receipt. [Core catalog with register bindings and software comparisons](multiply-core-catalog.json)

## Reproduce on a CPU

The existing free PACE CPU allocation 7241215 supplied one pinned CPU per stock comparison, with 120 seconds allowed per observer execution. Verification and export took 40.99 seconds elapsed and 40.81 CPU seconds (EDN), and 15.86 seconds elapsed and 15.77 CPU seconds (Huffbench). Zero new routing seeds, FPGA builds, model fits or queue submissions were required. These timings measure the cost of confirming the software change on PACE. [Allocation and CPU configuration](../allocation.json)

Run the archive replays from the repository root in the project Python environment. For the firmware runs, `$stock_dir` is the original stock capture workspace containing the named linked ELF and the `capture` subdirectory. Set `$observer` to the pinned FUSED=0 stock observer and `$objdump` to the matching RISC-V objdump. Use a fresh local output directory for each invocation. The stock capture and observer reproduction commands are in the linked reports. [Stock capture](../stock-shifts/README.md) · [Observer build](../cubic/README.md)

```bash
set -o pipefail
taskset -c "$cpu" python scripts/pace-research/constant_operand_transfer.py \
  | cmp - results/cpu-node-pace/software/constant-operand-transfer.json
python scripts/pace-research/multiply_core_catalog.py \
  | cmp - results/cpu-node-pace/software/multiply-core-catalog.json
program=huffbench  # or edn
out=$(mktemp -d)
taskset -c "$cpu" python scripts/pace-research/stock_double.py --program "$program" \
  --elf "$stock_dir/$program.elf" --flat "$stock_dir/capture/stock.bin" \
  --spike-log "$stock_dir/capture/commits.log" --observer "$observer" \
  --emit-elf "$out/control.elf" --emit-flat "$out/control.bin" --emit-pcs "$out/roi.pcs" \
  | cmp - "results/cpu-node-pace/software/$program-stock-double.json"
taskset -c "$cpu" python scripts/pace-research/stock_double_finder.py "$program" \
  --original-elf "$stock_dir/$program.elf" --control-elf "$out/control.elf" \
  --pcs "$out/roi.pcs" --objdump "$objdump" \
  | cmp - "results/cpu-node-pace/software/$program-stock-double-finder.json"
```

The combined CPU regression run passed 226 tests and 16 subtests. An independent repeat regenerated the Huffbench stock and optimized simulations, ELF and flat exports, normalized finder output, transfer receipt and core catalog. The JSON results matched byte for byte.
