# Capturing an input before it is overwritten

A subsequent PACE simulator replay measured the AHA early-capture firmware at 17,022,475 cycles, giving 1.3708× over optimized stock using the archived clocks. The earlier projection and the measured count agree. [Direct AHA replay](../optimized-transfer/aha-mont64.md)

On AHA-Mont64, moving a fused operation to the first of its three source instructions recovered 108,288 executions and removed 216,576 more retired instructions. On Nettle-AES, the same rule recovered 64,896 executions and removed 129,792 retirements. Both firmware changes passed the benchmark's output verifier in Spike. Neither program needed a new physical instruction. All comparisons here use the PicoRV32 configuration with ENABLE_MUL=1, ENABLE_DIV=1, ENABLE_FAST_MUL=0, iterative shifts and five-cycle registered PCPI singletons.

| Program | Physical singleton | Timed custom executions, before → after | Timed retirements, before → after | Hardware decision |
|---|---|---:|---:|---|
| AHA-Mont64, optimized software | +49 LUT4, 58.96 MHz | 379,008 → 487,296 | 3,717,835 → 3,501,259 | The first choice stays the same. The new firmware projects 1.3708× over optimized stock. |
| Nettle-AES, original software | +76 LUT4, 61.98 MHz | 146,016 → 210,912 | 3,791,328 → 3,661,536 | The candidate moves from third to second. Its best modeled speedup of 1.0854× is below the available first build's measured 1.1063×. |

The LUT and clock figures are historical ten-seed measurements for these physical cores. The new firmware has functional and retirement measurements. Direct integrated cycles for both new binaries remain open. [AHA firmware receipt](aha-optimized.json) · [AES firmware receipt](aes-early-capture.json)

## What changed in the compiler

At four hot AHA sites, an intervening instruction overwrites a source before the final ADD. Both inputs were already available at the first shift. Writing the fused result there preserves the surviving instructions' register values. Each of these sites executes 27,072 times. One additional static site is cold. The new mode requires the original input definitions, exact source members, dead intermediate results and an untouched destination between first member and root. It rejects opaque directives, inline entries, and potentially trapping instructions while a deleted temporary could still be observed. The ordinary and semantic-binding rewriters expose the opt-in flag `--early-input-capture`. As with the existing rewriter, the input is compiler-generated assembly whose block entries are modeled labels. [Implementation](../../../hw/engine/rewrite.py) · [Tests](../../../tests/test_early_input_capture.py)

In the optimized AHA software each new fusion replaces three operations whose combined cost exceeds the custom instruction by 15 modeled cycles. The projection saves 1,624,320 more cycles than the prior singleton proposal, taking it from 18,646,795 to **17,022,475 cycles**. The stock simulator measured 24,331,915 cycles on optimized software. The resulting projected 1.4294× cycle-only gain becomes **1.3708×** after applying the singleton's 58.96 MHz against stock's 61.48 MHz. Relative to the original 25,631,371-cycle stock firmware, the projection is 1.4440×. The older +82-LUT4 two-slot configuration actually measured 1.3358× on the original workload. The new singleton needs an integrated execution before it can claim a measured win. [Baseline and previous projection](../semantic-reuse/README.md)

The AHA checker verified all 488,448 custom results, including warm-up. It compared 9,862 ordered memory events and 459,207 conditional branch outcomes across the previous and revised firmware. The checker accounts for linked address changes and validates the two retirement-marker stores against the corresponding counter reads. On AES, every custom result passed its arithmetic check, and the checker reconstructed all 256 bytes of ciphertext and 256 bytes of decrypted plaintext in each execution. [AHA checker](../../../scripts/pace-research/aha_early_firmware.py) · [AES verification and command](aes-early-capture.md)

## Transfer across the archived shortlist

We rebuilt all eight original stock firmware images and reproduced their archived cycles and retirements on the retained stock simulator. We compared two pre-build policies over the same historical pool. Both use proved equivalent logical targets, the held-out resource-ridge area estimate, traced non-overlapping placements, and cycle-first ordering. The only change is the placement rule. An absent area estimate is recorded as null and receives the existing policy's zero overshoot penalty. Neither policy receives the unopened candidates' cycles, clocks, or area labels. See each program's stock hashes, per-core savings and ordered requests below. This retrospective comparison covers 70 program–candidate rows and 60 physical cores. It leaves candidates outside the original top-ten shortlists unevaluated, including any previously unplaceable formula this mode might enable.

| Program | Shortlisted singletons | Changes in pre-build ranking or modeled savings |
|---|---:|---|
| [AHA-Mont64](transfer/aha-mont64.json) | 10 | Three cores gained coverage. Both ADD and OR implementations still cover exactly the same work. |
| [CRC32](transfer/crc32.json) | 10 | No gain. |
| [EDN](transfer/edn.json) | 10 | One core gained 1,392 timed executions and 4,176 modeled cycles. Its request position was unchanged. |
| [Huffbench](transfer/huffbench.json) | 10 | No gain. |
| [Matmult-int](transfer/matmult-int.json) | 0 | The original eligible shortlist is empty. |
| [Nettle-AES](transfer/nettle-aes.json) | 10 | Two cores gained coverage. The mask/shift/add core moved up one place at all four caps. |
| [Nettle-SHA256](transfer/nettle-sha256.json) | 10 | No gain. |
| [WikiSort](transfer/wikisort.json) | 10 | No gain. |

All 32 first requests and all 32 three-request sets were unchanged. Four ordered three-request prefixes changed on AES. Re-linking the marked stock binaries also resolved all four incomplete overlap cases from the prior census. All 61 previously unaccounted executed site memberships lay entirely within already selected instructions (8 and 6 sites on AES, 24 and 23 on SHA-256). Additional synthetic area labels would not recover any of those sites. [Prior overlap census](../semantic-reuse/site-overlap.json)

The archive offers little leverage for choosing between the two equivalent AHA physical implementations. The ADD and OR forms tie at +44 forecast LUT4. They actually measured +49 and +50, respectively. Their median clocks differed by 0.23 MHz, ADD won six of ten paired seeds, and neither unit was on the reported critical arc in any seed. Recovering source placements changed the number of executed fusions by 108,288 on **both** implementations. We retained the deterministic formula tie-break. [ADD receipt](../../../hw/engine/results/builds/ec5462b8cfca.json) · [OR receipt](../../../hw/engine/results/builds/01ea79eebc99.json)

## Which build is worth spending?

At +100 LUT4, the original AES first pick already measured **1.1063× at +76 LUT4**. The new second pick uses that same area allowance and gains modeled coverage. Even at stock clock, however, its 1,476,384 modeled cycles saved leave 17,297,528 cycles, giving 1.0854×. It would need a clock ratio greater than 1.019 to beat the incumbent, and the scoring rule caps that ratio at one. Applying the same upper-bound cycle model to all nine unopened requests recommends **stopping after the first verified build**. This is a conditional model decision. The incumbent uses its original verified firmware, and no new AES hardware results establish the counterfactual stop's success rate. [Per-candidate ceilings](aes-after-first.json) · [Verified first build](../../../hw/engine/results/builds/83d544799261.json)

The higher-value hardware check is AHA on the existing +49-LUT4 design. Test the 17,022,475-cycle prediction on the expanded firmware, reproduce the archived singleton's original cycles as a control, and retain a matched stock clock before reporting a new hardware score. The accessible PACE caches held SHA-specific simulators, firmware and historical AHA receipts. We found no AHA integrated executable or routed netlist usable for this check. This iteration used zero new FPGA builds.

## Reproduce on the PACE CPU node

Use the pinned tool paths and CPU variables in the preceding study. The last command uses its retained reference directory (`reference/raw`), optimized control directory (`reference/control`) and Spike extension (`reference/ext.so`). Set `work` to a new scratch directory. The AES comparison uses the Nettle-AES directory created by the loop. [Pinned tools and baseline reproduction](../semantic-reuse/README.md)

```bash
set -euo pipefail
module load gcc/12.3.0 boost/1.82.0-atomic python/3.11.9
r=scripts/pace-research
study=results/cpu-node-pace/early-capture
runner=(env -i PATH="$cross:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" taskset -c "$cpu")
for program in aha-mont64 crc32 edn huffbench matmult-int nettle-aes nettle-sha256 wikisort; do
  mkdir "$work/$program"
  "${runner[@]}" timeout 180 "$py" "$r/early_capture_transfer.py" --program "$program" \
    --work "$work/$program" --cross "$cross" --embench "$embench" --yosys "$cad/bin/yosys" \
    --observer "$observer" | cmp - "$study/transfer/$program.json"
done
"$py" "$r/capture_headroom.py" --transfer "$study/transfer/nettle-aes.json" \
  --incumbent hw/engine/results/builds/83d544799261.json --cap 100 | cmp - "$study/aes-after-first.json"
mkdir "$work/aha-optimized"
"${runner[@]}" timeout 180 "$py" "$r/aha_early_firmware.py" --work "$work/aha-optimized" \
  --reference "$reference/raw" --control "$reference/control" --cross "$cross" --embench "$embench" \
  --spike "$spike_build/spike" --extension "$reference/ext.so" --yosys "$cad/bin/yosys" \
  | cmp - "$study/aha-optimized.json"
```

The eight stock-trace replays took 109.18 seconds sequentially on a PACE CPU. The AHA functional replay took 44.16 seconds and AES took 45.26 seconds. The allocation provided Xeon CPUs with a maximum of two native workers for this study and no additional queue wait. These times measure throughput on this node. A matched cross-host throughput comparison is unavailable. [Run and regression record](run.json)
