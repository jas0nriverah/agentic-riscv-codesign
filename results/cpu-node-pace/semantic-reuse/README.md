# One physical instruction covers two hot AHA-Mont64 expressions

The first AHA-Mont64 instruction picked by the area-and-cycle policy can serve **379,008 timed executions at 14 sites**, up from 216,576 at eight sites. The compiler used ADD at some sites and OR at others to combine the low bit of one input with the left-shifted second input. Those bits are disjoint. One physical operation produces the correct result at both groups of sites with the same operand order. The model still ranks the same physical core first at all four integrated area caps. Its updated firmware removes 758,016 retired instructions. [Pre-build decisions](aha-choices.json) · [Verified program and placements](aha-firmware.json)

| Program and implementation | Integrated LUT4 delta | Program cycles | Median MHz | Speedup vs original stock |
|---|---:|---:|---:|---:|
| Original AHA software on stock PicoRV32 | 0 | 25,631,371 measured | 61.48 | 1.0000× |
| Archived ADD singleton, original ADD sites | +49 | 21,949,579 measured | 58.96 | **1.1198× measured** |
| Archived two-slot ADD and OR, both groups | +82 | 19,188,235 measured | 62.67 | **1.3358× measured** |
| Same +49 singleton, firmware sends both groups to slot zero | +49 | 19,188,235 projected | 58.96 | **1.2810× projected** |

All hardware comparisons use PicoRV32 with ENABLE_MUL=1, ENABLE_DIV=1, ENABLE_FAST_MUL=0, iterative shifts and the registered five-cycle PCPI instruction. The integrated area and median routed clock in the last row come from the actual +49 core. The projected cycles come from two independent sources. The pre-build model prices 379,008 disjoint three-operation substitutions at 17 cycles saved each, giving 6,443,136 cycles saved. The archived two-slot CPU measured that exact saving. The program targeting the single slot passed Spike. A direct integrated execution of that firmware is outstanding. The repository clamps the clock ratio at one, so the two-slot core's higher frequency earns no extra speedup. [Singleton measurement](../../../hw/engine/results/builds/ec5462b8cfca.json) · [Two-slot measurement](../../../hw/engine/results/builds/bd4b30362fb1.json)

At +100 the two-slot alternative already fits and has the best measured score of these configurations. The primary comparison allows one physical instruction. The singleton projection gains 0.1612× over its original verified configuration while using the same physical core. The additional coverage came from the compiler. Both one-build policies chose the same core and their first-three physical requests also matched. This experiment establishes no reduction in the number of attempts or new measured hardware speedup. [One- and three-attempt choices](aha-choices.json)

## What was checked

The pre-build ranker receives the original firmware, verified stock ROI PCs, all eligible placements, frozen resource-ridge isolated predictions and the AHA-excluded median integrated offset. It rebuilds all ten marked stock binaries, verifies byte identity and prices only non-overlapping completed placements. Both equivalent implementations have a predicted integrated cost of +44 LUT4. With identical newly covered work, the formula tie-break picks ADD. The physical ID is preserved throughout selection. The area, clock and program results for the held-out candidates are outside the selection inputs. [Ranker](../../../scripts/pace-research/aha_binding_choices.py) · [Stock-only input](stock-input.json)

The stock simulator reproduced all 25,631,371 cycles and 4,475,851 retirements. The marked binary matched the original flat image. All 16 static site groups reproduced the archived member PCs, assembly, placement and execution counts, including two unexecuted ADD sites. The two fused images differ only in the funct3 bit at the six OR instructions. Spike ran both binaries and matched every ordered PC, privilege and logged architectural effect. It separately checked the pre-write operands and outputs of 379,904 custom operations over the full run. Both programs retired 3,717,835 instructions in the timed window and exited successfully. The archive supplies site-level provenance and counters. It does not publish hashes of the original AHA flat binaries. [Program receipt](aha-firmware.json)

We also regenerated both PCPI engines from their respective archived generator revisions. A sequential SAT proof checked reset, the outputs in arbitrary matching state, and the next-state relation for all input words and handshakes under slot remapping. Omitting the remap and swapping the physical inputs both yielded counterexamples. The proof covers the PCPI interface, including results and ready/wait signals. It does not execute a complete CPU with the remapped firmware. [Formal receipt](aha-engine-proof.json)

## How much does the instruction add over optimized software?

On this iterative-shift PicoRV32, doubling a register with `add rd,rs,rs` saved two cycles per executed `slli rd,rs,1`. The verified stock CPU executed 649,728 such shifts. The optimization reduced measured program cycles from 25,631,371 to **24,331,915**, a **1.0534× speedup at zero extra LUT4**. Both programs returned the correct benchmark output, retired 4,475,851 instructions and followed the same ordered PCs. [Matched software measurement](aha-software.json)

The optimized firmware still binds all 14 executed sites to the +49 singleton. The custom instruction subsumes 379,008 of the shift replacements. Counting only the remaining 270,720 saves another 541,440 projected cycles. The combined estimate is **18,646,795 cycles**, **1.2514× over optimized stock** and **1.3182× over original stock**, using the archived 58.96 MHz singleton and 61.48 MHz stock clocks. Spike verified the output and all architectural effects across 3,730,000 commits. The estimate awaits a direct execution of this firmware on the integrated singleton. At stock clock the projected gain is 1.3049× over optimized stock. The historical singleton clock costs 0.0535× of that gain. A matched execution could test the cycle projection with the existing hardware design before spending another route. [Overlap, functional checks and projection](aha-software.json)

## Does this transfer?

The 60 shortlisted physical singleton formulas cover 78 executed program–candidate entries by exact formula identity. Allowing proved port swaps, tied inputs and x0 bindings covers **82 of the 213 executed entries** among the 348 inventory rows. The four extra entries belong to Nettle-AES and SHA-256. Across all 309 distinct inventory formulas, 69 have at least one proved implementation among the 60 cores. The matcher uses fingerprints to discard unequal candidates. Every accepted match has a structural, modular-polynomial or SAT proof. [Formula census by program](catalog.json)

Twenty-five program–core pairs could each implement two different executed logical targets. Archived instruction addresses covered 21 pairs fully. In **12 of those 21**, overlap rules out any additional retirement savings. All three CRC32 groups and four fully covered SHA groups fall into that category. Nine have positive upper bounds, including both AHA implementations of the ADD/OR pair. Four AES/SHA pairs lack complete archived PC evidence. These are bounds on source sites. The AHA first request received a complete new firmware check. [Overlap diagnostics and missing sites](site-overlap.json)

| Program with fully traced positive cases | Physical cores with room to improve | Largest possible additional retired instructions, per core |
|---|---:|---:|
| AHA-Mont64 | 5 | 324,864 |
| EDN | 2 | 5,568 |
| WikiSort | 2 | 402 |

The AHA singleton realized its full 324,864 additional retired instructions in Spike. Adding more training circuits would leave the missing six executed OR sites untouched. Their recovery depended on proving the shared operation and emitting it at both sets of sites. [Program trace](aha-firmware.json)

The same equivalence tests found two full-function duplicates in WikiSort's held-out integrated-area calibration fold after exact formula and build exclusion. Removing them reduced support from 42 to 40 cores. The median offset remained +46 LUT4, and **all 128 one- and three-attempt prefixes matched** across the frozen resource-ridge and base217 replays. That result concerns the area calibration only. The frozen predictors retain their original training sets. The measured placement change on AHA makes semantic grouping a better next investment than expanding this calibration dataset. [All folds and outcomes](area-folds.json)

## Reproduce on the PACE CPU

Use an empty job-local directory in `work`, the pinned OSS CAD Suite in `cad`, the xPack bin directory in `cross`, Embench at revision `0466a18e4f6b47e19598d7c6ba72916d54b68f65` in `embench`, and the retained FUSED=0 stock observer in `observer`. Set `spike_build`, `spike_src`, and `dtc_bin` to the pinned Spike build, its source, and device-tree compiler bin directory. Select one allocated CPU in `cpu` and an absolute project Python executable in `py`. [CPU toolchain](../setup/tools.json) · [Spike and observer provisioning](../stock-shifts/README.md)

```bash
set -euo pipefail
module load gcc/12.3.0 boost/1.82.0-atomic python/3.11.9
work=$(mktemp -d)
mkdir "$work/raw" "$work/rank" "$work/control"
research=scripts/pace-research
study=results/cpu-node-pace/semantic-reuse
taskset -c "$cpu" timeout 60 g++ -std=c++20 -O2 -shared -fPIC \
  -iquote "$spike_build" -iquote "$spike_src/riscv" -iquote "$spike_src" \
  -iquote "$spike_src/softfloat" -iquote "$spike_src/disasm" \
  "$research/aha_shift_spike.cc" -o "$work/ext.so"
runner=(env -i PATH="$cross:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" taskset -c "$cpu")
"${runner[@]}" timeout 350 "$py" "$research/aha_bound_firmware.py" --work "$work/raw" \
  --embench "$embench" --cross "$cross" --spike "$spike_build/spike" --extension "$work/ext.so" \
  --observer "$observer" --yosys "$cad/bin/yosys" > "$work/result.json"
cmp "$work/result.json" "$study/aha-firmware.json"
"${runner[@]}" timeout 150 "$py" "$research/aha_software_control.py" --work "$work/control" --reference "$work" \
  --embench "$embench" --cross "$cross" --spike "$spike_build/spike" --extension "$work/ext.so" \
  --observer "$observer" --yosys "$cad/bin/yosys" | cmp - "$study/aha-software.json"
"${runner[@]}" "$py" "$research/aha_binding_choices.py" --raw "$work/raw" --out "$work/rank" --cross "$cross" \
  --embench "$embench" --yosys "$cad/bin/yosys" --stock-identity "$study/stock-input.json" | cmp - "$study/aha-choices.json"
taskset -c "$cpu" "$py" "$research/prove_aha_engine.py" --yosys "$cad/bin/yosys" | cmp - "$study/aha-engine-proof.json"
taskset -c "$cpu" "$py" "$research/semantic_catalog.py" --yosys "$cad/bin/yosys" | cmp - "$study/catalog.json"
taskset -c "$cpu" "$py" "$research/semantic_site_overlap.py" "$study/catalog.json" | cmp - "$study/site-overlap.json"
taskset -c "$cpu" "$py" "$research/semantic_fold_audit.py" --yosys "$cad/bin/yosys" | cmp - "$study/area-folds.json"
```

The CPU comparison used the existing free allocation. Firmware reconstruction, stock cycle checking and the two Spike runs with complete trace comparison took 46.67 seconds elapsed and 46.34 worker CPU seconds on a single Xeon CPU. The allocation waited one second originally and the experiment incurred zero additional queue time. No new FPGA builds or routing jobs were necessary. There is no matched cross-host execution for a throughput comparison. An initial compiler invocation inherited host GCC search paths and failed to locate the RISC-V compiler backend. The reproduction command uses the xPack bin directory on a clean PATH. [Allocation](../allocation.json)

The independent optimized-software replays took 41.95 and 41.71 seconds elapsed on one CPU each. Their program, firmware and trace receipts matched byte for byte. All 318 targeted regression tests and 28 subtests passed. [Timings, toolchain issues and regression scope](run.json)
