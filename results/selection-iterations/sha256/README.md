# SHA-256 candidate discovery review

The full SHA-256 Sum1 expression is the first singleton worth testing on this workload. The pinned stock binary executes it 60,800 times in 24 places. Each instance consists of 11 instructions. The archived finder had a five-instruction limit, so its shortlist contained fragments of Sum1. The stock trace, formula semantics and rewrite can all be checked before spending an FPGA build. Sum1 has the RV32 semantics of the standard `sha256sum1` instruction. The experiment uses the project's custom encoding and tests discovery of a known useful instruction. [RISC-V specification, section 31.4.30](https://docs.riscv.org/reference/isa/v20240411/unpriv/scalar-crypto.html)

## How the candidate was found

The experimental search starts at each executed arithmetic instruction and follows its input dependencies back to a single register value. It keeps groups of 2–11 operations that pass the existing legality checks. Within each formula it counts nonoverlapping stock instructions and ranks by projected cycles saved on the configured CPU. It consumes a stock ELF and a stock PC trace. It uses no SHA names, rotation constants or FPGA outcomes.

Sum1 ranked **first of 21** distinct one-input formulas. A separate SHA-aware checker compared it with the rotate/XOR reference on 1,060 inputs, including every single-bit input. It also linked the marked program and checked that its bytes matched stock before counting placements. A clean stock run reproduced 3,854,209 retired instructions and 20,276,586 cycles. The trace contains 3,854,208 PCs between the two counter reads. This workload informed the 11-operation bound. Ranking it first establishes that the search can recover a known operation on this workload. [Generic search](../../../scripts/selection-iterations/discover_unary_cones.py) · [Ranked results](unary.json) · [Independent semantic and placement checks](sigma.json)

As a control, the same 11-operation search on the existing PicoJPEG stock trace returned 51 distinct formulas. Its first pick, `srli(slli(in0,16),16)`, has only two operations. The projected 1,352,736 saved cycles match the existing second pick in the archived requests. This shows the larger search can also return a familiar small candidate. PicoJPEG has prior project exposure and this control measures discovery only. [PicoJPEG comparison](../workloads/picojpeg-requests.json)

## What the measurements support

All projections below assume PicoRV32 with `ENABLE_MUL=1`, `ENABLE_DIV=1`, `FAST_MUL=0`, iterative shifts and five cycles per registered custom instruction. Stock takes 20,276,586 cycles. The reference clock for the archive is 61.48 MHz. The native comparison needs its own matched stock clock.

| Candidate | Verified static placements | Dynamic fusions from stock trace | Cycles at the declared configuration | Speedup at stock clock | Clock required to exceed the archived 1.0285× |
|---|---:|---:|---:|---:|---:|
| Archived singleton rank 1 | 24 | 60,800 | 19,060,586 measured | 1.0638× | 59.44 MHz |
| Archived ranks 1 + 2 together | 48 | 121,600 | 17,844,586 projected | 1.1363× | 55.65 MHz |
| Archived ranks 1 + 2 + 3 together | 72 | 182,400 | 16,628,586 projected | 1.2194× | 51.86 MHz |
| Full Sum1, one instruction | 24 | 60,800 | 16,202,986 projected | **1.2514×** | **50.53 MHz** |

The first singleton used +79 LUT4 and routed at 59.44 MHz, yielding 1.0285×. For the sets, we reran the joint rewriter and matched every chosen placement, source instruction and stock execution count to the singleton receipts. The projections assume additive cycle savings. For full Sum1, six fixed shifts, three additions and two XORs cost 72 modeled stock cycles, giving 67 cycles saved per fusion. Measured integrated LUT4, modified cycles and ten-seed median Fmax are still needed for all three proposed cores. The rounded break-even clocks assume these cycle projections and the archived stock clock. [Joint placement receipt](joint.json) · [Archived singleton receipt](../../../hw/engine/results/builds/94f7746af1cc.json)

## What else could improve

- **Ranking more of the existing pool.** SHA-256 has 67 candidate formulas, 57 with executed placements. The top ten have measured results and one more has a verified result from an existing core. Twelve of the 46 remaining candidates have estimated stock-clock speedups above the archived winner. The highest estimated one, finder rank 11, would need 60.01 MHz. Four measured variants of that rotate pattern routed at 58.38–59.35 MHz. This is evidence for prioritizing a larger expression, with uncertainty about all unbuilt variants. [Placement inventory](../../../hw/engine/results/placeability.csv) · [Extra verified joins](../../model-evidence-audit/diagnostics.json) · [Routed shortlist](../../../hw/engine/results/sweep-top10-placeable.csv)
- **Shortening the custom-instruction handshake.** Saving one cycle on each of the 60,800 executions of the incumbent would yield about 1.0318× at its measured clock. The best measured singleton lost 0.0353× to clock degradation, and none of its ten reported critical paths traversed the custom unit. Changing the interface has limited upside on this particular instruction. [Registered interface](../../../hw/engine/units.py) · [Winning core timing](../../../hw/engine/results/builds/94f7746af1cc.json)
- **More synthetic inference.** The existing cycle model already predicted all ten measured SHA-256 cycle reductions exactly. Five top variants saved the same 1,216,000 cycles and each used +79 LUT4, but their routed scores spanned 1.0010× to 1.0285×. Generating more isolated area predictions cannot expose an 11-operation formula excluded before inference. [Frozen estimates](../../pace-cycle-selection/points.json) · [Model transfer audit](../../model-evidence-audit/README.md)

## Next hardware decision

Use SHA-256 as a development workload. On one matched PACE stock core, measure the incumbent and the full Sum1 singleton, keeping the existing interface, software, pins, ten seeds and +250 integrated LUT4 cap fixed. Check program output, custom instruction function and measured cycles first. Measure integrated area and apply the repository clock rule. Success is a higher verified feasible speedup than the incumbent on that same toolchain. A subsequent held-out family is needed to establish generalization or fewer builds. The two multi-instruction sets answer a separate architectural question and are outside this singleton comparison.

## Reproducing the results

Use the xPack RV32 toolchain recorded in the [PACE environment](../../pace-cycle-selection/native/environment.json) and the repository's Embench submodule at `0466a18e4f6b47e19598d7c6ba72916d54b68f65`. Set `EMBENCH` to that source directory and `RISCV_PREFIX` to the absolute toolchain executable prefix. The compressed stock trace is 3,592 bytes. Rebuilding the ELF and replaying it requires no FPGA tool or model weights. From the repository root run the following commands in a shell with the cross toolchain active.

```sh
work=$(mktemp -d)
unset GCC_ROOT COMPILER_PATH GCC_EXEC_PREFIX LIBRARY_PATH CPATH
export PATH="$(dirname "$RISCV_PREFIX"):$PATH"
result=results/selection-iterations/sha256
scripts_dir=scripts/selection-iterations
xz -dc "$result/stock-window-pcs.u32.xz" > "$work/pcs.u32"
"${RISCV_PREFIX}gcc" -march=rv32im -mabi=ilp32 -O2 -std=gnu17 \
  -DCPU_MHZ=1 -DWARMUP_HEAT=1 -I "$EMBENCH/support" -nostartfiles \
  -T src/spike-setup/memory-layout.ld hw/sw/startup.S benchmarks/embench-hooks.c \
  "$EMBENCH/support/main.c" "$EMBENCH/support/beebsc.c" \
  "$EMBENCH/src/nettle-sha256/nettle-sha256.c" -lm -o "$work/stock.elf"
python3 "$scripts_dir/discover_unary_cones.py" "$work/stock.elf" "$work/pcs.u32" \
  --objdump "${RISCV_PREFIX}objdump" --placement-receipt "$result/sigma.json" > "$work/unary.json"
diff -u "$result/unary.json" "$work/unary.json"
python3 "$scripts_dir/sha256/audit_sigma.py" --stock-elf "$work/stock.elf" \
  --embench "$EMBENCH" --prefix "$RISCV_PREFIX" --pcs "$work/pcs.u32" \
  --out "$work/sigma-offline.json"
"${RISCV_PREFIX}gcc" -march=rv32im -mabi=ilp32 -O2 -std=gnu17 \
  -DCPU_MHZ=1 -DWARMUP_HEAT=1 -I "$EMBENCH/support" \
  -S "$EMBENCH/src/nettle-sha256/nettle-sha256.c" -o "$work/nettle-sha256.s"
python3 scripts/selection-iterations/check_sha256_joint.py "$work/nettle-sha256.s" \
  --prefix "$RISCV_PREFIX" > "$work/joint.json"
diff -u results/selection-iterations/sha256/joint.json "$work/joint.json"
```

The offline sigma audit reproduces the recorded placements, stock image and trace hashes, four formula-reference checks and the 67-row historical finder comparison. Three fields refer to a live stock simulation and are null during offline replay. To refresh those fields, pass `--observer /path/to/stock-observer` in place of `--pcs`. The workload collector's `observe_stock` function builds that observer against the stock Verilator model. [Observer source and build recipe](../../../scripts/selection-iterations/workloads/collect_embench_placement.py)

At the original five-operation bound, the experimental search agreed with the exhaustive finder's unary subset on all 13 formulas and 200 site memberships. Run `python -m pytest -q tests/test_candidates.py tests/test_cycle_selection.py tests/test_unary_cones.py` for the 21 targeted regression checks. These include distinct register definitions, a shared dependency and overlapping sites.
