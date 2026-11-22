# Stock shift latency and the next build

For qrduino, the original stock trace corrected the estimated savings on the first build from 927,255 to 534,835 cycles. All performance results here use PicoRV32 with `ENABLE_MUL=1`, `ENABLE_DIV=1`, `FAST_MUL=0`, iterative shifts and the registered PCPI interface.

| Workload | Decision | Result under the sequential-multiplier PicoRV32 configuration |
|---|---|---|
| EDN, +250 / +500 / +750 LUT4, up to three attempts | Decide whether the next register-shift instruction can improve a verified 1.0060× incumbent | Even its largest modeled shift savings give 1.00401× at stock clock. Stop after the first candidate in each scenario. The old second attempt measured 0.9796× and +113 LUT4. |
| qrduino, +250 LUT4, up to three attempts | Decide which instruction to request after the verified 1.0239× incumbent | The former follow-up cannot exceed 1.01822× within the cycle model. The next request becomes `srli(add(mul(in0,in0),in0),1)`. Its qrduino outcome is unavailable. |
| Other archive program/cap/build scenarios | Compare the old and bounded adaptive requests | The remaining 61 of 64 ordered prefixes agree, including every one-attempt scenario. All 64 best verified speedups agree. |

EDN's first instruction measured +93 LUT4. On its 34,849,402-cycle stock workload, the bound allows up to 139,200 saved cycles for the follow-up. The actual saving was 105,792. Across 70 archive memberships and three qrduino measurements, none exceeded the modeled upper bound and 70 equaled it. The 73 observations include reused cores. This is conditional on the archived placement counts, straight-line instruction costs, five-cycle custom interface and clamped clock convention. [Detailed audit, candidate IDs and outcomes](headroom.json) · [Fixed comparison](protocol.md)

Across the 32 three-attempt archive scenarios, the prior adaptive policy spent **67** attempts across 16 distinct core IDs. The bounded policy spent **64** across 15. Both recovered the shortlist oracle in all 32. With the exact staged evaluator, both still required **64 mappings and 494 routing seeds**. In the previous policy the three removed attempts stopped after simulation. The scenarios reuse the same EDN core at different caps. This is an avoided simulation in each independent replay with no new hardware runs or measured elapsed-time improvement. [Archived stage comparator](../../selection-iterations/routing/README.md)

The upper-bound mode enumerates no hardware. RV32 uses the bottom five bits of a shift amount. PicoRV32's iterative shifter advances four bits at a time when possible and then one bit at a time. The longest case takes ten iterations for a shift by 31. When multiple expression-tree occurrences might have been separate stock instructions, the upper estimate selects the most expensive duplicates consistent with the real instruction count. The original estimator uses the cheapest ambiguous duplicates and a uniform mean of five shift iterations. [CPU shifter](../../../hw/rtl/picorv32.v) · [Cost model](../../../hw/engine/cycle_cost.py)

The pre-build audit found six potentially profileable candidates in the 100 shortlist rows from the original archive, qrduino, PicoJPEG and SGLIB. Across 35 program/cap scenarios, even the most favorable supported shift-latency changes cannot reverse a pair touching the first three fixed requests. The selector sorts integrated budget overshoot first, placed instruction savings second and estimated cycles third. The profile can still change the reported tolerance for a routed clock loss. For the first qrduino pick, the uniform model predicted 6.76% tolerance and the measured stock operand distribution gives 3.90%. [Candidate and pair audit](prebuild-order-audit.json)

## Reproduce the staged-cost comparison

Run with Python 3.11 from the repository root using a fresh temporary directory. For the live selector, add `--cycle-upper-bound` to `rank-next` and supply the matched stock baseline and previous verified attempts as before.

```sh
work=$(mktemp -d)
python scripts/replay_selection_headroom.py replay --cycle-upper-bound --output "$work/bounded.json"
python scripts/replay_staged_routing.py --adaptive-source "$work/bounded.json" --output "$work/stages.json"
python scripts/pace-research/shift_headroom_audit.py "$work/bounded.json" "$work/stages.json" \
  | cmp - results/cpu-node-pace/stock-shifts/headroom.json
```
