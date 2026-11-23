# PACE results and engineering conclusions

**One additional integrated hardware build delivered a 1.4763× speedup on optimized matmult and 1.4388× on optimized EDN at +154 LUT4.** The strongest end-to-end CRC32 result was **2.2591× over the original stock program**, combining software optimization and the custom instruction. The hardware contribution over optimized CRC32 was **1.5945×** using its published clock convention. Stock won on H.264. [Final speedup statistics](cpu-node-pace/final-speedups/) · [Optimization mathematics](../docs/optimization-math.md) · [PACE figures](../docs/figures/pace/)

| Program | Integrated cap | Best reported comparison | Evidence |
|---|---:|---|---|
| CRC32 | +750 | Cycle-first 1.5945× vs optimized stock, frequency 1.0833× on its first request. Uses archived clocks. | [Cycles and frequency conventions](cpu-node-pace/optimized-transfer/crc32.md) |
| Matmult | +250 | Dedicated carry 1.4763× vs four-column stock, 1.8478× including the software change vs original stock. | [Paired hardware runs](cpu-node-pace/hard-carry/README.md) |
| EDN | +250 | Same core 1.4388× vs FIR-unrolled stock. | [Validated measurements](cpu-node-pace/hard-carry/validation.json) |
| AHA-Mont64 | +100 | Earlier input capture on an existing +49 LUT4 core achieved 1.3708× over optimized stock. | [Transfer measurements](cpu-node-pace/optimized-transfer/README.md) |
| SHA-256 | +250 | Full Sum1 reached 1.2430× at +79 LUT4. The fragment at the same cost scored 0.9983×. | [Native build comparison](cpu-node-pace/measurement/README.md) |
| QRduino | +250 | Both policies picked the +73 core at 1.0239× in replication. The same core gave 1.0258× over later table-optimized software. | [Pilot](pace-cycle-selection/native/pilot.json) · [Software transfer](cpu-node-pace/build-acquisition/qr-simulator-replay.md) |
| H.264 | +250 | Stock at 1.0000×. Dedicated carry reached 0.99735× on the post-transfer three-site patch. | [Initial abstention](cpu-node-pace/heldout-transfer/README.md) · [Matched replay](cpu-node-pace/hard-carry/h264-replay.json) |

Across the three programs evaluated with the shared core at +250, selecting the fastest feasible option per program gives a **1.3050× arithmetic mean and 1.4388× median**. In the separate seven-program portfolio across different caps and studies, the maximum is **1.5945×**, arithmetic mean **1.3070×**, and median **1.3708×**. Both summaries include the H.264 stock fallback. The CRC32 end-to-end result uses an earlier software baseline and sits outside both aggregates. [Program timings, build provenance and averaging rules](cpu-node-pace/final-speedups/) · [AI and optimization slides (PDF)](../docs/slides/ai-use.pdf) · [PowerPoint](../docs/slides/ai-use.pptx)

## How much hardware work was saved?

On the 32 retrospective three-request program–cap scenarios, the frozen acquisition rule reached all 32 shortlist oracles using 53 requests, 53 maps and 477 seed routes. Placement-aware frequency reached 29 oracles using 84 requests, 63 maps and 517 routes. Against a stronger fixed cycle-first ordering, the 31 avoided requests saved simulations. Both orders took 53 maps and 477 routes under the staged evaluator. The same benchmarks recur at multiple caps. These are cold-campaign replay counts. [Per-program decisions and stage accounting](cpu-node-pace/build-acquisition/README.md)

The original inventory contained 348 entries across eight programs and 309 formulas. Zero executed placements occurred in 135 entries under the measured rewriter, and 123 after a later revision. The measured shortlist comprised 70 rows and 60 distinct cores from seven nonempty programs. Nine formulas reused a build across programs. Frozen isolated-area predictions matched 69 rows and 59 cores. The selected shortlist cannot estimate success across all candidates or unseen programs. [Denominators, unmatched prediction and oracle gaps](pace-hardware-selection/README.md)

## What changed the engineering decision?

- **Area.** A diagnostic model lowered isolated-area MAE from 14.67 to 2.20 LUT4 on 59 covered cores. Both models still found the feasible oracle on 27 of 32 first requests. This makes additional synthetic data a lower priority than testing improvements to actual build decisions. [Model audit](model-evidence-audit/README.md)
- **Cycles.** On original CRC32, candidates with equal retirement savings differed by 0.3814× in first-pick speedup at +750. Cycle-aware selection found the 1.4388× multiply on build one. [Cycle replay](pace-cycle-selection/README.md)
- **Clock.** Routing reversed 24 of 68 published cycle-only improvements. On the serial multiplier, dedicated FPGA carry cells raised the median clock from 45.50 to 61.98 MHz and reduced integrated area by 16 LUT4. Cycles stayed identical. The multiplier was on the limiting path in all ten earlier routes and none of the new routes. [Critical paths](cpu-node-pace/hard-carry/physical.json)
- **Compute.** The new integrated experiment took 388.77 seconds elapsed and 378.69 worker CPU seconds on one PACE CPU. A separate matched trial of eight simulations took 51.24 seconds serially and 27.04 on two workers, a 1.895× host throughput gain. [Hardware receipt and protocol](cpu-node-pace/hard-carry/README.md) · [Throughput trial](cpu-node-pace/optimized-transfer/throughput.md)

The next informative build is the eight-iteration Booth implementation against dedicated carry under the same +250 cap. Its source and mapped circuit each passed 4,145 tests at 87 standalone LUT4. Its integrated area, cycles and clock remain open. [Isolated evidence](cpu-node-pace/hard-carry/booth/isolated.json)

## Evidence index

[All PACE CPU studies](cpu-node-pace/) · [Original hardware inventory and measurements](../hw/engine/results/) · [QR replication](pace-cycle-selection/native/) · [Targeted area screens](pace-targeted-area/) · [Selection iterations](selection-iterations/) · [ML benchmarks and validation](README.md) · [Research plots](../docs/figures/research/)

The raw archives cover [hard carry](cpu-node-pace/hard-carry/raw-evidence.tar.xz), [LUT carry](cpu-node-pace/shared-serial-measurement/raw-evidence.tar.xz), [SHA-256](cpu-node-pace/measurement/raw-evidence.tar.xz), and [QRduino](pace-cycle-selection/native/evidence.tar.gz). A [supplementary archive](cpu-node-pace/retained-pace-inputs.tar.xz) preserves additional firmware, simulators, build logs and diagnostic outputs. The hardware work used the authorized substitute revision `668c368f`; the initially requested checkpoint and roadmap were unavailable. Each study records its own inputs, scope and protocol.
