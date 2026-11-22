# Two-column blocking for matmult-int

Two-column blocking reduced the measured program window from **26,300,272 to 22,545,062 cycles**, a 14.28% reduction and **1.1666× speedup** on the retained PicoRV32. It adds 192 bytes to the flat program image and uses zero extra LUT4. [Measurement and trace hashes](matmult-two-column.json)

The historical matmult-int inventory contains one formula with zero executed placements. Early input capture made no build requests at any of the four area caps. The stock program still executes 368,000 low-word multiplies over its 46 timed matrix products. Those multiplies take roughly 14.72 million cycles under the repository’s 40-cycle PicoRV32 service model, about 56% of the measured 26,300,272-cycle window. The retained core has the M extension enabled with the one-step iterative multiplier, the divider, dual-port registers and a two-stage shifter. The observer supplies zero-wait RAM. [Historical inventory](../../pace-hardware-selection/inventory.json) · [Matched prior stock run and early capture](../early-capture/transfer/matmult-int.json) · [PicoRV32 configuration](../../../hw/rtl/core_top.v) · [Cycle model](../../../hw/engine/cycle_cost.py)

## Software experiment

The blocked kernel handles two output columns at a time. It reuses the load from A and keeps two accumulators in registers, then stores each finished result. Each output still adds its 20 products in the original index order. The private call uses disjoint global buffers, allowing the compiler to omit stores of unobserved partial sums. The two input copies per iteration and the public alias-capable `Multiply` and `Test` definitions are preserved. This recipe changes a scratch copy of the pinned Embench source and uses the same GCC 15.2 flags for both firmware builds. [Recipe and trace auditor](../../../scripts/pace-research/matmult_software.py)

| Timed event | Stock | Blocked |
|---|---:|---:|
| Retired instructions from counter markers | 3,179,290 | 2,418,036 |
| Low-word multiplies | 368,000 | 368,000 |
| Word loads | 772,809 | 588,947 |
| Conditional branches | 396,567 | 203,367 |
| Result matrix stores | 386,400 | 18,400 |
| Input matrix stores | 36,800 | 36,800 |

The stock observer and Spike run the same firmware bytes except for the startup instruction that configures Spike’s trap vector. The runs check the original benchmark verifier, ordered retired PCs, each product’s input operands and result, both input copies per repetition, and all 400 final output words for each of the 46 timed repetitions. The separate reference calculation reproduces the generator and dot products. It accounts for GCC’s scheduling of the second column’s multiply before the first column’s multiply at each index.

## Serial multiply transfer

The existing EDN serial PCPI implementation computes the full signed product of the two low halfwords. It can compute the low-word RV32 products in the private blocked kernel under the following static conditions.

- In the linked Embench program, `main` calls `initialise_benchmark` before the warmup or timed call to `benchmark_body`. Initialization starts with `Seed = 0`, then fills the two reference matrices sequentially. The nonnegative recurrence `(133 * Seed + 81) % 8095` stays in `[0, 8094]`, with the largest intermediate below 1.1 million. This bound holds for all generated elements.
- For each warmup and timed repetition, `benchmark_body` copies exactly 1,600 bytes from each reference matrix to its own working matrix before entering the private kernel. The latter has one source-level caller and receives the three separate 20×20 RV32 `long` arrays. In the linked blocked firmware, the bases of `ArrayA`, `ArrayB` and `ResultArray` are `0x80000e20`, `0x80001aa0` and `0x80002720`. Loads stay within the two copied 1,600-byte spans and writes stay within the separate 1,600-byte output span. The row and column loops cover every output and the index loop visits all 20 terms. The copies and single-threaded call sequence preserve the input bounds through both static multiply sites.
- The operands need at most 13 unsigned bits, so signed-16 multiplication returns the same 32-bit result. Even the worst permitted 20-term sum, `20 * 8094² = 1,310,256,720`, fits in signed RV32. This proves the two low-word MULs at `0x8000029c` and `0x800002a0` in the pinned blocked binary. The public `Multiply` interface accepts arbitrary `long` matrices and supports aliasing. A binary rewrite of its shared body based only on the benchmark’s observed operands would change its general semantics. Keep the replacement inside the private entry. The initialization multiplies also lie outside this proof.

The Spike traces observed operands from 3 to 8,046, a maximum product of 62,622,222 and a maximum output of 469,270,935. The blocked kernel splits the 368,000 timed products evenly between the two certified PCs.

The existing EDN instruction and serial unit provide a hardware candidate for both workloads. The unit uses 136 standalone LUT4s and 54 flip-flops. Its +181 integrated screening estimate uses the historical +45 integration reserve. Substituting the two matmult-int sites at the EDN model’s 21 cycles per instruction saves a projected 6,992,000 cycles, yielding 15,553,062 cycles and a 1.4496× speedup over blocked software at stock frequency. The combined candidate would need to retain more than 68.99% of stock frequency to beat blocked software. The serial candidate’s PicoRV32 program cycles, integrated area and routed timing remain unmeasured. [EDN serial unit and pre-build evidence](../narrow-multiply/README.md)

The same-layout binary patch substitutes the existing EDN signed-16 opcode at the two certified PCs. Spike runs the patched firmware with the exact extension previously used for EDN. Both runs exit successfully with identical ordered commit effects and multiply operands and results. The custom run also matches the earlier independent matrix audit, including 368,000 timed products, 46 complete output matrices, and 2,418,036 timed retirements from the counter markers. Each site executes the custom instruction another 4,000 times in warmup. Only the two authenticated instruction words change in the ELF and flat firmware. [Functional receipt](matmult-serial-spike.json) · [Replay script](../../../scripts/pace-research/matmult_serial_spike.py)

## Reproduction

Run from the repository root with the retained stock observer and pinned Spike, xPack cross tools, Embench source and Spike runtime dependencies. Set `cpu` to one allowed CPU and use an empty work directory.

```bash
work=$(mktemp -d)
PYTHONPATH=. taskset -c "$cpu" python scripts/pace-research/matmult_software.py \
  --work "$work" --cross "$cross_bin" --embench "$embench" \
  --observer "$stock_observer" --spike "$spike" > "$work.json"
```

Use the retained EDN Spike extension, whose executable hash is pinned in the EDN functional receipt. The program-only replay emits the patched Spike ELF and Pico flat image alongside the logs.

```bash
serial_work=$(mktemp -d)
PYTHONPATH=. taskset -c "$cpu" python scripts/pace-research/matmult_serial_spike.py \
  --blocked "$work/blocked" --work "$serial_work" --cross "$cross_bin" \
  --spike "$spike" --extension "$edn_extension" > "$serial_work.json"
```
