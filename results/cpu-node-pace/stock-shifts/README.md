# Stock shift latency and the next build

Fresh stock traces on the PACE CPU node reproduced the archived instruction sequences for qrduino, EDN and Huffbench. Observed shift amounts corrected all three comparable cycle estimates to the measured savings. All performance results here use PicoRV32 with `ENABLE_MUL=1`, `ENABLE_DIV=1`, `FAST_MUL=0`, iterative shifts and the registered PCPI interface.

| Workload | Decision | Result under the sequential-multiplier PicoRV32 configuration |
|---|---|---|
| EDN, +250 / +500 / +750 LUT4, up to three attempts | Decide whether the next register-shift instruction can improve a verified 1.0060× incumbent | Even its largest modeled shift savings give 1.00401× at stock clock. Stop after the first candidate in each scenario. The old second attempt measured 0.9796× and +113 LUT4. |
| qrduino, +250 LUT4, up to three attempts | Decide which instruction to request after the verified 1.0239× incumbent | The former follow-up cannot exceed 1.01822× within the cycle model. The next request becomes `srli(add(mul(in0,in0),in0),1)`. Its qrduino outcome is unavailable. |
| Other archive program/cap/build scenarios | Compare the old and bounded adaptive requests | The remaining 61 of 64 ordered prefixes agree, including every one-attempt scenario. All 64 best verified speedups agree. |

EDN's first instruction measured +93 LUT4. On its 34,849,402-cycle stock workload, the bound allows up to 139,200 saved cycles for the follow-up. The actual saving was 105,792. Across 70 archive memberships and three qrduino measurements, none exceeded the modeled upper bound and 70 equaled it. The 73 observations include reused cores. This is conditional on the archived placement counts, straight-line instruction costs, five-cycle custom interface and clamped clock convention. [Detailed audit, candidate IDs and outcomes](headroom.json) · [Fixed comparison](protocol.md)

Across the 32 three-attempt archive scenarios, the prior adaptive policy spent **67** attempts across 16 distinct core IDs. The bounded policy spent **64** across 15. Both recovered the shortlist oracle in all 32. With the exact staged evaluator, both still required **64 mappings and 494 routing seeds**. In the previous policy the three removed attempts stopped after simulation. The scenarios reuse the same EDN core at different caps. This is an avoided simulation in each independent replay with no new hardware runs or measured elapsed-time improvement. [Archived stage comparator](../../selection-iterations/routing/README.md)

The upper-bound mode enumerates no hardware. RV32 uses the bottom five bits of a shift amount. PicoRV32's iterative shifter advances four bits at a time when possible and then one bit at a time. The longest case takes ten iterations for a shift by 31. When multiple expression-tree occurrences might have been separate stock instructions, the upper estimate selects the most expensive duplicates consistent with the real instruction count. The original estimator uses the cheapest ambiguous duplicates and a uniform mean of five shift iterations. [CPU shifter](../../../hw/rtl/picorv32.v) · [Cost model](../../../hw/engine/cycle_cost.py)

The pre-build audit found six potentially profileable candidates in the 100 shortlist rows from the original archive, qrduino, PicoJPEG and SGLIB. Across 35 program/cap scenarios, even the most favorable supported shift-latency changes cannot reverse a pair touching the first three fixed requests. The selector sorts integrated budget overshoot first, placed instruction savings second and estimated cycles third. The profile can still change the reported tolerance for a routed clock loss. For the first qrduino pick, the uniform model predicted 6.76% tolerance and the measured stock operand distribution gives 3.90%. [Candidate and pair audit](prebuild-order-audit.json)

## Stock-only predictions checked against existing cores

| Program and formula | Stock ROI instructions | Uniform estimate | Stock-profile estimate | Measured cycles saved | Prior routed speedup |
|---|---:|---:|---:|---:|---:|
| qrduino · `andi(sra(in0,in1),1)` | 2,774,780 | 927,255 | 534,835 | 534,835 | 1.0239× at +73 LUT4 |
| EDN · `sra(srai(slli(in0,16),16),in1)` | 3,466,138 | 111,360 | 105,792 | 105,792 | 0.9796× at +113 LUT4 |
| Huffbench · `sll(in0,addi(in1,-1))` | 2,131,015 | 2,464 | 1,144 | 1,144 | 0.9774× at +209 LUT4 |

The comparison covers the three profiled candidates for which this study has a matched core measurement. The collector produced histograms for 6 of 124 qrduino placement entries, 2 of 24 EDN entries and 1 of 20 Huffbench entries. It retained an abstention reason for every remaining entry. EDN's shift ran 5,568 times, equally split between amounts 13 and 16. Both take four shifter iterations. The uniform estimate charged five. That core used 34,743,610 program cycles and routed at 60.04 MHz median. qrduino's core used 13,191,525 cycles and routed at 61.9120 MHz median. Huffbench used 8,637,059 cycles and routed at 60.09 MHz median. The clock results come from earlier singleton builds. All three workloads and their prior outcomes were known. [EDN profile](edn-profile.json) · [Huffbench profile](huffbench-profile.json) · [qrduino profile](qrduino-profile.json) · [Existing qrduino measurements](../../pace-cycle-selection/native/pilot.json)

Across the 64 bounded archive scenarios and the observed qrduino prefix, the adaptive gate reached a profileable candidate six times after verifying an incumbent above 1.0×. The legal maximum already justified skipping each of the six. Exact shift histograms therefore avoided zero additional attempts beyond the maximum-latency rule with this frozen order. Three encounters were the same EDN candidate under different caps. The other three were distinct qrduino candidates. The second requested qrduino core has no outcome. [Per-gate bounds and incumbents](headroom.json)

The PACE stock binary for each workload had a different ELF digest from the historical host. Before producing a profile, we matched the entire normalized trace digest and the benchmark markers. On qrduino the FPGA flat image also matched the archived hash. On EDN the normalized output matched all 347,274,687 bytes by SHA-256. The capture step plus normalization took 50.49 seconds of elapsed time and 50.16 seconds of process CPU time on one pinned core. Its separate batch profiling pass took 21.76 seconds elapsed and 21.58 seconds of process CPU time. qrduino's Spike invocation alone took 5.55 seconds elapsed. Its wrapper used a 115-second timeout inside the recorded 120-second allowance. The jobs ran inside the existing CPU allocation. The shared Spike tool build retried after a home quota error and completed in scratch. This experiment has no paired cross-machine timing or new FPGA measurements. [EDN predeclared comparison](edn-protocol.json) · [EDN capture](edn-source.json) · [Huffbench capture](huffbench-source.json) · [Checks and stage timings](validation.json) · [qrduino program and tools](qrduino-source.json)

## Reproduce the staged-cost comparison

Run with Python 3.11 from the repository root using a fresh temporary directory. For the live selector, add `--cycle-upper-bound` to `rank-next` and supply the matched stock baseline and previous verified attempts as before.

```sh
work=$(mktemp -d)
python scripts/replay_selection_headroom.py replay --cycle-upper-bound --output "$work/bounded.json"
python scripts/replay_staged_routing.py --adaptive-source "$work/bounded.json" --output "$work/stages.json"
python scripts/pace-research/shift_headroom_audit.py "$work/bounded.json" "$work/stages.json" \
  | cmp - results/cpu-node-pace/stock-shifts/headroom.json
```

## Reproduce the profiled selection

Use the release's original prediction files, the checked-in stock receipts and the frozen placement CSV. The comparison can run offline.

```sh
ref=b64716a2b94b332fdbced677869620bb949c073d:results/2026-10-13-prospective/final/inference
work=$(mktemp -d)
study=results/cpu-node-pace/stock-shifts
for model in v1 resource; do git show "$ref/$model.json" > "$work/$model.json"; done
python scripts/replay_cycle_selection.py rank --program qrduino \
  --placement results/pace-cycle-selection/native/placement.csv \
  --original-points "$work/v1.json" --resource-points "$work/resource.json" \
  --cap 250 --builds 3 --stock-cycles 13726360 \
  --stock-cycle-profile "$study/qrduino-profile.json" --stock-profile-receipt "$study/qrduino-source.json" \
  --output "$work/rank.json"
cmp "$work/rank.json" "$study/qrduino-rank.json"
python scripts/pace-research/shift_order_audit.py --output "$work/order.json"
cmp "$work/order.json" "$study/prebuild-order-audit.json"
```

For an independent EDN or Huffbench stock capture, set `embench` to a checkout of Embench at `0466a18e4f6b47e19598d7c6ba72916d54b68f65`, `cross` to the xPack 15.2.0-1 RISC-V executable directory, and `spike` to the executable built from `f8a060b7bea8da6f738f193ed1b66b665978d092`. Use absolute paths. On this PACE node Spike used the `boost/1.82.0-atomic` module and the pinned `dtc` on PATH. Set `program` to `edn` or `huffbench`. Select one allocated CPU in `cpu` and an empty directory on job-local scratch in `work`. Run the following from the repository root.

```sh
mkdir -p "$work/src/spike-setup" "$work/benchmarks"
cp src/spike-setup/startup.S src/spike-setup/memory-layout.ld "$work/src/spike-setup/"
cp benchmarks/embench-hooks.c "$work/benchmarks/"
ln -s "$embench" "$work/benchmarks/embench"
(
  cd "$work" || exit 1
  env -i PATH="$cross:/usr/bin:/bin" taskset -c "$cpu" timeout 60 "$cross/riscv-none-elf-gcc" \
    -march=rv32im -mabi=ilp32 -O2 -std=gnu17 -DCPU_MHZ=1 -DWARMUP_HEAT=1 \
    -I benchmarks/embench/support -nostartfiles -T src/spike-setup/memory-layout.ld \
    src/spike-setup/startup.S benchmarks/embench-hooks.c benchmarks/embench/support/main.c \
    benchmarks/embench/support/beebsc.c "benchmarks/embench/src/$program/lib$program.c" -lm -o "$program.elf"
)
placement=hw/engine/results/placeability.csv
taskset -c "$cpu" timeout -k 3 210 python scripts/pace-research/archive_shift_source.py \
  --program "$program" --work "$work/capture" --elf "$work/$program.elf" --objcopy "$cross/riscv-none-elf-objcopy" \
  --spike "$spike" --placement "$placement" > "$work/source.json"
taskset -c "$cpu" timeout -k 3 120 python scripts/profile_fusion_shifts.py --batch --program "$program" \
  --commits "$work/capture/commits.log" --candidates "$work/capture/candidates.json" \
  --stock-image "$work/capture/stock.bin" --placement "$placement" --stock-receipt "$work/source.json" \
  --output "$work/profile.json"
python - "$work/profile.json" "$program" <<'PY'
import json, sys
from pathlib import Path
fresh = json.loads(Path(sys.argv[1]).read_text())
ref = json.loads(Path(f"results/cpu-node-pace/stock-shifts/{sys.argv[2]}-profile.json").read_text())
assert fresh["status"] == "verified" and fresh["candidates"] == ref["candidates"]
PY
```
