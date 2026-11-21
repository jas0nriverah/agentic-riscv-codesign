# ISAForge selection iterations

The [SHA-256 discovery follow-up](sha256/README.md) recovers the full Sum1 calculation from the stock binary. It ranks first among 21 one-input formulas, with 24 verified placements covering 60,800 executions. The integrated-core comparison is pending.

A software-only change on WikiSort produced the largest new verified improvement. Deleting two redundant stack-pointer adjustments saved 118,758 measured cycles on the stock PicoRV32, yielding **1.01747× at zero added LUT4**. The original custom-instruction shortlist's best was 1.0023× on the original binary. The comparable custom implementation of the two adjustments achieved 0.9857× at +51 LUT4. The stock RTL, verified output and clock are common to the software comparison. This result supports testing a compiler alternative whenever a selected expression reduces to an input. Re-evaluate hardware on the edited binary before claiming any combined speedup. [Source, liveness, original image and measurements](software/README.md)

| Program and integrated cap | Engineering decision | Evidence |
|---|---|---|
| WikiSort, any cap | Remove the verified same-register identity in software | 6,916,129 → 6,797,371 simulated program cycles, two fewer instructions on each of 19,793 executions |
| CRC32, +750 | Keep the constant-multiply custom instruction | 1.4388× on the first attempt, +624 LUT4. This remains the highest verified hardware speedup in the shortlist |
| EDN, +100 | Consider candidates beyond the original three after a verified improvement | The adaptive third attempt found a +93-LUT4 instruction at 1.0060×, improving on the original prefix's 1.0050× |
| qrduino, +250 | Simulate the next candidate before spending ten routes | After the shared first pick reached 1.0239×, both remaining simulations in the original measured prefix were already too slow to beat it at the stock clock |

## Selection quality and measurement cost

The hardware replay uses eight programs, four integrated caps, a free 1.0× stock fallback and a shortlist with 70 measured program–candidate memberships on 60 distinct cores. Four program–cap scenarios had an empty shortlist. The 32 scenarios at each allowance reuse measurements. All hardware scores use PicoRV32 ENABLE_MUL=1, ENABLE_DIV=1, FAST_MUL=0 and the ten-seed clamped clock rule. One attempt represents one candidate, including a rejected or incomplete build. Winner counts below concern the original programs. The new software binary is a separate comparison.

| Three attempts per program and cap | Charged attempts / simulations | Integrated mappings | Routing seed runs | At shortlist oracle |
|---|---:|---:|---:|---:|
| Current selector, exhaustive routing | 84 | 84 | 840 | 31/32 |
| Current selector, staged measurements | 84 | 53 | 476 | 31/32 |
| Adaptive selector, exhaustive routing | 67 | 67 | 670 | 32/32 |
| Adaptive selector, staged measurements | 67 | 64 | 494 | 32/32 |

The staged evaluator uses measured program cycles, then mapped integrated area, then each actual routing seed. It issues a stop only when the candidate cannot improve the verified incumbent under the declared protocol. It reproduced every fixed-prefix endpoint. At one attempt it saved nine seed runs out of 280 with identical scores. It exposes a read-only next-action command and an optional, time-limited single-worker driver using the existing engine make targets. [Protocol, bounds, per-program costs and commands](routing/README.md)

The adaptive selector makes an earlier, less certain decision with estimated cycles. It can skip a candidate and use the remaining allowance on a different one. At one attempt it makes the same choices. At three it added nine over-budget attempts and improved only EDN +100. Once both methods use staged measurements, the adaptive rule costs **11 more mappings and 18 more seed runs** for this gain, despite requesting 17 fewer candidates. This distinction matters when choosing a default. The changed second qrduino request has no saved hardware outcome. A native test of the original second request took 18.98 seconds, reproduced the previous program counters, and stopped before synthesis. A subsequent paired run measured 18.76 s staged and 157.04 s exhaustive for this candidate, saving 138.28 s with the same retained speedup. [Matched native timing](routing/paired/README.md) [All gains, regressions and missing outcomes](headroom/README.md)

## Next workload

Two fresh stock traces resolved the placement question. PicoJPEG had 100 eligible formulas out of 123. All five evaluated rankers agreed on the same first two at +250 LUT4, with predicted clock-loss tolerances of 6.39% and 7.17%. It would exercise real hardware efficiently but cannot separate those policies within two builds.

On sglib-combined, all 20 discovered candidates had executed placements. Both policies request the same first core. For the second, frequency requests a high-product expression estimated at +2,459 integrated LUT4. The structural and frozen forest selectors request a small alternative estimated at +76.80 and +73.08 respectively. That alternative tolerates only 0.415% clock loss on its cycle estimate. This makes sglib-combined a concrete test of avoiding an over-budget attempt. A distinct program speedup is uncertain. Both families have prior isolated-area exposure. The exact PACE stock traces, candidate requests and training overlap are documented in the [workload inventory](workloads/README.md).

**Next change to use in a pilot.** Enable the exact staged evaluator on a sequential, single-program comparison first. Keep both selection policies visible. Time the same candidates, simulator, mapper and router with and without the gate in matched allocations, including the cost of waiting for an incumbent. Measure the best verified feasible speedup at the fixed cap plus elapsed and worker time. The measured WikiSort software result and the archived seed savings give stronger reasons to do this before scaling synthetic inference to 10,000 circuits. Extra isolated predictions supply neither a faster software baseline nor a measured routed clock.

## Checkpoint and verification

The parent checkpoint is `1f190c892e0d`; the staged stop protocol was committed at `6c09a76b`. Measurements used the existing free ICE CPU allocation 7205838. The native qrduino check verified the historical source files against the approved PACE pilot build receipt. Native stock program checks used pinned RISC-V sources and tools. The initial selection iterations reused archived FPGA outcomes. The follow-up paired timing check repeated one integrated map and ten routes on the previously measured qrduino candidate. [Check commands and results](checks.txt) · [Native simulation validation](routing/native-stop.md)
