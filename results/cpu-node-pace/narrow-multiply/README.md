# A serial signed multiplier changes the first EDN build request

At **+250 integrated LUT4 and one build**, the implementation-aware screen requests a serial signed 16×16 multiplier for optimized EDN. The same operation implemented as a one-cycle combinational expression is forecast at +803.71 LUT4. We constructed the serial PCPI unit from **136 LUT4s and 54 flip-flops** and verified the replacement firmware in Spike. The CPU's integrated LUT delta, program cycles and routed clock remain unmeasured. [Pre-build decision](headroom.json) · [Reproducible measurement inputs](prepared.json)

| EDN implementation | Area evidence | Modeled cost per replacement | Projected program cycles at 546,273 replacements | Projected speedup at stock clock |
|---|---|---:|---:|---:|
| Optimized software, original multiplier | +0 integrated | 40 cycles per stock MUL | **34,823,302 measured** | 1.0000× |
| One-cycle combinational PCPI | Frozen forest estimates 758.71 isolated LUT4. Adding the held-out +45 offset gives +803.71 integrated. | 5 | 15,703,747 | 2.2175× |
| Serial PCPI | Explicit standalone circuit uses 136 LUT4, 54 FF. Screening value with +45 reserve is +181. | 21 | 24,444,115 | **1.4246×** |

The serial circuit includes its request decoder, response and state. Adding the original integration reserve to that complete unit is a heuristic, since the historical reserve was estimated for combinational datapaths. The 49 calibration cores exclude EDN and duplicate formula/build identities. Their integration offsets range from +6 to +132 LUT4. The +250 allowance leaves 114 LUT4 beyond this particular serial circuit. The screen requests it at +250, +500 and +750 and abstains on the remaining ranking at +100. The frozen combinational model has no serial state or latency input. [Model receipt](model.json) · [Explicit circuit and formal checks](serial-lut-witness.json)

**How much clock degradation can EDN tolerate?** With the modeled 21-cycle service, the serial core must retain **70.20% of stock clock** to beat the verified software. It must retain **70.95%** to beat the most optimistic existing finder candidate even if that competitor keeps the full stock clock. The size-four finder has 24 formulas on this binary. Giving each one every reported occurrence, ignoring placement conflicts and charging the maximum native variable-shift latency, the largest projected saving is 370,359 cycles or 1.01075×. The serial projection saves 10,379,187 cycles. All timing-adjusted comparisons still require the repository’s ten-seed median clock and its clamp at stock. [All 24 candidates and thresholds](headroom.json)

The production selector now prices this serial implementation separately from a combinational formula. The same stock analysis recovers the verified FIR patch and all four hot multiply sites on typed matmult-int. [Software controls and live selection](stock-selection.md)

## Why these sites qualify

The pass propagates signed and unsigned width bounds along the linked RV32 control-flow graph. A signed halfword load establishes a signed-16 bound. An unsigned halfword load can require 17 signed bits. The pass joins predecessor bounds, starts fresh at external entries and call continuations, and abstains when computed transfers are unresolved. It uses no measured candidate cycles or area to prove a site. Both EDN firmware variants have certified control flow under the stated immutable-code, conventional-return and trap-entry assumptions. [Proof implementation](../../../scripts/pace-research/narrow_multiply_sites.py) · [Proof for both binaries](../software/edn-narrow-multiply.json)

EDN executed low-word MUL 573,417 times at 26 timed PCs. The static proof qualified **546,273 executions at 15 PCs (95.27%)**. The original stock trace observed another 21,576 signed-16 matches at seven sites. These sites were excluded because the program could supply wider values. Four more sites executed 5,568 wider multiplies. Each accepted replacement uses one instruction, leaving the retired count at 3,466,139. Frequency measured as retired instructions saved gives this candidate zero merit. The faster stock binary retains the earlier zero-LUT doubling edit. [Trace and executed operands](../software/edn-narrow-execution.json) · [Measured stock baseline](../software/edn-stock-double.json)

The Spike extension and both hardware implementations use slot zero, custom-0 opcode 0x0b, funct7=2 and funct3=0. Each returns the full signed 32-bit product of the low halfwords. Stock and patched runs exited successfully. All 3,510,000 ordered commit PCs, privilege modes and logged architectural effects matched; all low-MUL operands and results matched in order. The validator independently compared each result with RV32 arithmetic, including cases where the destination aliases a source. The primary evidence is a development workload and one input. The input-independent width proof supplies the justification for each substitution. [Functional replay and firmware hashes](../software/edn-narrow-execution.json)

## What the serial circuit proves

Each request latches two 16-bit operands. The circuit runs sixteen arithmetic steps. Before step i the low bit of the 32-bit product register is bit i of the original multiplier. It conditionally adds the multiplicand to the high half, sign extending the sum to 17 bits, then shifts the combined register right. The last step subtracts the multiplicand when bit 15 is set, giving the original multiplier its signed weight. After sixteen shifts the original low half has shifted out, and each contribution has its proper power of two. The unit holds the result until the request is released. Sixteen extra edges relative to the archived five-cycle PCPI service give the 21-cycle whole-CPU estimate. [Reference RTL](../../../hw/engine/prototypes/pcpi_signed_mul16_serial.v)

The explicit iCE40 circuit uses LUT4 and DFF primitives. Its standalone count comes directly from the emitted hardware. Two SAT checks with unconstrained initial state proved equal ports for all matching current states and equal next states across all 54 state bits. The behavioral and primitive circuits each passed 4,145 transactions, including signed extrema, upper-half garbage, reset/abort, stretched valid and unsupported encodings. The structural unit and its adapter also elaborated against the stock PicoRV32 top with FUSED=2. Physical routing, integrated utilization and instruction retirement timing were outside these checks. [Primitive generator](../../../scripts/pace-research/serial_mul16_lut_witness.py) · [Verification receipt](serial-lut-witness.json)

On the original EDN program, the historical full-width fast multiplier achieved **1.7373× measured** after clock adjustment, using **+2,912 integrated LUT4**. The present candidate aims to trade some of that speed for an area cost within +250. One matched integrated EDN measurement would test this decision. Compare the optimized stock image with the exact structural serial core, charge one singleton attempt, verify outputs and cycles and route the same ten seeds against matched stock. Success requires measured integrated delta ≤250 and timing-adjusted speedup >1.0×. This package stages that comparison. The existing CRC32 specification remains a separate pending experiment. [Historical fast multiplier](../../../hw/results/fastmul-probe.csv) · [Prepared EDN protocol](prepared.json)

## Stronger software competitor and hardware preflight

Five-way FIR unrolling subsequently reduced verified EDN software to **32,912,956 cycles at zero extra LUT4**. Beating that available software with the frozen candidate firmware now requires more than **74.27%** of stock clock at the modeled 24,444,115 candidate cycles. The comparison driver preserves the original 34,823,302-cycle primary control and provides a separate decision against the faster binary. [Software result and decision](../software/edn-fir-unroll.md)

Yosys hierarchy checking on the full FUSED=2 top retained all 136 explicit LUT4 and 54 flip-flop primitives before mapping. The CPU-node preflight reproduced the frozen firmware and structural hardware hashes, the simulation harness and the toolchain. The driver uses one allocated CPU, a 1,740-second experiment limit and a 240-second stage limit. It records a matched stock build and at most one candidate build, verifies the stock image on both cores and runs the patched image on the candidate. It maps both integrated CPUs and routes stock and candidate for seeds 1–10 using the same 12 MHz target, including over-budget candidates. Raw reports, netlists, stage outputs and timings go in a new evidence directory. A failed, incomplete or over-budget attempt retains the software fallback. The preflight spent zero builds. [PACE preflight](hardware-preflight.json) · [Driver](../../../scripts/pace-research/measure_edn_serial.py) · [Offline verifier](../../../scripts/pace-research/verify_edn_serial.py)

Run the preflight on a pinned CPU in the free ICE allocation. The remaining commands reproduce the frozen comparison when an additional candidate-build opportunity is available. Set `evidence` to a new durable directory with space for the raw outputs.

```bash
module load gcc/12.3.0 python/3.11.9
taskset -c "$cpu" python scripts/pace-research/measure_edn_serial.py preflight --cad "$cad"
taskset -c "$cpu" timeout -k 5 1800 python scripts/pace-research/measure_edn_serial.py measure \
  --cad "$cad" --output "$evidence"
python scripts/pace-research/verify_edn_serial.py "$evidence"
python scripts/pace-research/edn_fir_decision.py --evidence "$evidence"
```

## CPU reproduction

All new work ran in the existing free PACE CPU allocation. The final verified Spike audit took 74.82 seconds elapsed and 72.03 seconds of worker CPU time on one pinned CPU, including both runs and commit checking. One cold descriptor and frozen forest prediction took 7.49 seconds elapsed and 7.12 seconds worker CPU. An initial descriptor run using the Python 3.11 module failed its linked-library hash check. The exact-source runtime configured with the Python 3.14 module passed the existing checks. The Spike runtime also requires the pinned device-tree compiler on PATH. Neither environment failure produced a measurement used here. No FPGA builds, new area labels or model fits were run. [Allocation](../allocation.json) · [Descriptor build and library pins](../portable-inference/exact-source/build.json)

The preparation step rebuilds the exact verified FPGA-startup stock and custom firmware plus the structural unit and adapter using committed inputs only. Use a new output directory. The headroom replay also consumes the ordered PCs and optimized Spike ELF exported by the stock software experiment. [Firmware export commands](../software/stock-double-and-transfer.md)

```bash
set -euo pipefail
dir=results/cpu-node-pace/narrow-multiply
out=$(mktemp -d)
taskset -c "$cpu" python scripts/pace-research/prepare_edn_serial.py --output "$out" | cmp - "$dir/prepared.json"
taskset -c "$cpu" python scripts/pace-research/narrow_multiply_sites.py | cmp - results/cpu-node-pace/software/edn-narrow-multiply.json
taskset -c "$cpu" python scripts/pace-research/serial_mul16_lut_witness.py --verify "$cad" | cmp - "$dir/serial-lut-witness.json"
taskset -c "$cpu" python scripts/pace-research/edn_narrow_headroom.py --elf "$control_elf" --pcs "$pcs" --objdump "$objdump" | cmp - "$dir/headroom.json"
taskset -c "$cpu" "$cad/bin/iverilog" -g2012 -t null -s core_top -Pcore_top.FUSED=2 \
  "$cad/share/yosys/ice40/cells_sim.v" hw/rtl/{core_top,picorv32}.v "$out"/{pcpi_engine,signed_mul16}.v
```

For a complete functional rerun, use the archived EDN stock capture, the same Spike build and device-tree compiler, and the optimized control ELF. Use the pinned model environment and independent exact-source Yosys installation to regenerate the area diagnostic. [Stock capture](../stock-shifts/README.md) · [Model environment](../portable-inference/exact-source/README.md)

```bash
taskset -c "$cpu" timeout 60 g++ -std=c++20 -O2 -shared -fPIC \
  -iquote "$spike_build" -iquote "$spike_src/riscv" -iquote "$spike_src" \
  -iquote "$spike_src/softfloat" -iquote "$spike_src/disasm" \
  scripts/pace-research/edn_narrow_mul_spike.cc -o "$out/narrow.so"
PATH="$dtc_bin:$PATH" taskset -c "$cpu" timeout 180 python scripts/pace-research/edn_narrow_execution.py \
  --stock-elf "$stock_dir/edn.elf" --stock-log "$stock_dir/capture/commits.log" \
  --proof results/cpu-node-pace/software/edn-narrow-multiply.json --control-elf "$control_elf" \
  --spike "$spike_build/spike" --extension "$out/narrow.so" > "$out/spike.json"
taskset -c "$cpu" timeout 120 "$model_py" scripts/pace-research/exact_source_sha.py \
  --cad "$descriptor_cad" --candidates "$dir/request.json" | cmp - "$dir/model.json"
```

A rebuilt extension can have a different binary hash. Check its recorded source, the authenticated firmware, matched effect digests, counts and verdicts against the receipt.

The combined regression run passed 247 tests and 18 subtests. On a separate checkpoint replay, the static-width receipt, implementation headroom, primitive-level simulation and SAT verification, and prepared firmware manifest reproduced byte for byte. The complete candidate CPU hierarchy also passed Verilator lint with FUSED=2 and the explicit primitive unit.
