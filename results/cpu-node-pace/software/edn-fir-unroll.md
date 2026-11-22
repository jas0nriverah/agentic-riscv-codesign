# Five FIR taps per iteration give EDN 1.0580× at zero extra LUT4

Changing one fixed-trip inner loop in Embench EDN reduced the measured program window by **1,910,346 cycles** on the stock PicoRV32. Both binaries use the previously verified doubling optimization. The test reused the same stock CPU simulator with the iterative multiplier, divider and shifts. Each ran the benchmark verifier successfully. The source change costs 104 bytes of executable text and zero FPGA builds. EDN is a known development workload with one benchmark input. [Measured counters and firmware hashes](edn-fir-unroll.json)

| Software on the same CPU | Program cycles | Retired instructions | Executable bytes |
|---|---:|---:|---:|
| Previous doubling optimization | 34,823,302 | 3,466,139 | 3,040 |
| Doubling plus five-way FIR unroll | **32,912,956** | **2,945,009** | 3,144 |

The interval contains 4,350 outputs of a 50-tap filter. The original inner loop incremented two pointers and branched once per tap. The new loop loads taps at five fixed offsets, accumulates in the same order, then advances the pointers and branches. All 521,130 fewer retired instructions were inside FIR. Per-site counts identified the loop before measurement. The pre-build estimate of 1,914,000 saved cycles exceeded the measured saving by 3,654. The recompiled function also needs callee-saved registers. [Source transformation and experiment](../../../scripts/pace-research/edn_fir_software.py)

The original stock FPGA flat image, cycle counts and complete ordered instruction addresses reproduced the earlier stock receipt. An independent Spike execution matched the stock simulator's full sequence of timed PCs for each binary. All 573,417 timed operand pairs and low-word multiplication results matched in order between binaries, including the 217,500 FIR multiplications. Later benchmark code overwrites FIR output. We therefore reconstructed each 50-tap sum independently and compared the address offset and value of each of the 4,350 FIR stores during execution. [Trace and per-site results](edn-fir-unroll.json) · [Independent trace validator](../../../scripts/pace-research/edn_fir_trace.py)

## The hardware decision at +250

| Alternative | Result relative to the faster software |
|---|---|
| Strongest original measured EDN singleton, +93 integrated LUT4 | 34,640,602 verified cycles. Even at stock frequency it would reach only 0.9501×. All ten original cores lose the cycle comparison at +250. |
| Ordinary finder on earlier optimized firmware | None of its 24 size-four formulas can match the unrolled software, even with the modeled maximum cycle saving and stock clock. |
| Frozen serial candidate on earlier optimized firmware | At its modeled 24,444,115 cycles, the candidate must retain **more than 74.27%** of stock clock to beat available software, up from 70.20%. Its predeclared comparison still uses the earlier stock firmware. |
| Same serial implementation applied to the unrolled program | The width proof covers 546,273 timed multiplications at 19 sites. The patched firmware matches the original Spike execution. At 21 cycles per replacement this projects 22,533,769 cycles and **1.4606×** at stock clock. [Functional verification](edn-fir-serial-spike.md) |

On the faster binary the ordinary finder again reports 24 formulas. Its largest optimistic saving is 370,359 cycles, at most 1.0114×. The serial alternative needs more than 69.24% of stock frequency at its projected service time to beat that ceiling. The LUT allowance is +250 integrated. Only the serial unit's 136 standalone LUT4s and 54 flip-flops have been established. The build would determine integrated area, cycles and clock. [Per-core replay across all four caps](edn-fir-decision.json) · [Frozen hardware inputs and preflight](../narrow-multiply/README.md)

Reapplying the same pre-build rule requests the serial implementation first at +250, +500 and +750. At +100 its estimated integrated area exceeds the allowance and the rule abstains on the remaining order. The pre-build comparison uses the cycles of the binary on which candidate savings were estimated. It compares the resulting candidate cycles against separately verified software at zero hardware cost. A candidate that can only tie that software at stock clock has no path to improvement under the clamped-clock rule. The deployable comparison needs an exact firmware identity as well as a matched workload and CPU configuration. [Decision replay](../../../scripts/pace-research/edn_fir_decision.py)

## PACE execution

The complete paired run and audit took **75.03 seconds elapsed and 74.73 worker CPU seconds** on one pinned Xeon CPU in the existing free ICE allocation. The allocation originally waited one second in the queue. This experiment added zero queue time. These are verification costs on PACE. A matched execution on another host would be needed to establish a host speed advantage. [Stage timings](edn-fir-timing.json) · [Allocation](../allocation.json)

An initial reference check rejected the newly linked ELF. The six differing bytes were GCC's random temporary object name in a non-loadable string table. Naming the startup object explicitly gives deterministic ELF hashes. We verified the complete linked flat image, all observer symbols, benchmark counters and the ordered stock PC digest against the archived reference before accepting either measurement. [Software verifier](../../../scripts/pace-research/edn_fir_software.py)

## Reproduce on one CPU

Set `embench` to the pinned Embench source tree, `cross` to the xPack toolchain bin directory, `spike` to the pinned Spike executable and `observer` to the retained FUSED=0 observer. One software run compiles both binaries, simulates them sequentially on the existing stock executable, traces them in Spike, checks the outputs and reruns the candidate finder. Set `cpu` to one allocated CPU, place temporary data in job-local scratch and provide the pinned device-tree compiler on PATH. [Source and tool versions](../stock-shifts/README.md) · [Stock observer build](../cubic/README.md)

```bash
set -euo pipefail
work=$(mktemp -d)
mkdir "$work/raw"
PATH="$dtc_bin:$PATH" taskset -c "$cpu" timeout -k 5 330 python scripts/pace-research/edn_fir_software.py \
  --embench "$embench" --cross "$cross" --spike "$spike" --observer "$observer" --work "$work/raw" \
  > "$work/receipt.json"
cmp "$work/receipt.json" results/cpu-node-pace/software/edn-fir-unroll.json
python scripts/pace-research/edn_fir_decision.py --software "$work/receipt.json" \
  | cmp - results/cpu-node-pace/software/edn-fir-decision.json
```

A second run from a fresh scratch directory reproduced the complete measurement receipt and the four-cap decision JSON byte for byte. The combined regression suite passed 302 tests and 28 subtests. The original EDN headroom receipt also reproduced byte for byte after sharing its finder calculation with this comparison.
