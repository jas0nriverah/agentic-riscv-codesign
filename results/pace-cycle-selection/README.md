# Choosing one PicoRV32 instruction under an integrated LUT4 cap

The cycle-aware tie-break found the 1.4388× CRC32 instruction on the first build at +750 LUT4. At +500, both revised policies spent their first build on the same +624-LUT4 core and fell back to stock. These are retrospective results from a preselected shortlist. Every performance figure on this page uses **PicoRV32 ENABLE_MUL=1, ENABLE_DIV=1, FAST_MUL=0**, iterative shifts, and a single registered PCPI instruction.

## Retrospective shortlist replay

Each cell gives the best feasible timing-adjusted program speedup after **one / three** attempts, with stock available at 1.0000×. Frequency and the original isolated-area merit policy had identical endpoint speedups. The two changes were declared in order before the comparative replay. Model development had already seen the CRC32 example. [Protocol](protocol.md) · [Every attempt, charge, failure class and oracle gap](decisions.json)

| Program | Extra LUT4 cap | Frequency or original merit | Cycle tie-break | Revised area + cycle | Shortlist oracle |
|---|---:|---:|---:|---:|---:|
| aha-mont64 | all | 1.1198 / 1.1198 | 1.1198 / 1.1198 | 1.1198 / 1.1198 | 1.1198 |
| crc32 | 100, 250 | 1.0574 / 1.0574 | 1.0000 / 1.0661 | 1.0661 / 1.0661 | 1.0661 |
| crc32 | 500 | 1.0574 / 1.0574 | 1.0000 / 1.0661 | 1.0000 / 1.0661 | 1.0661 |
| crc32 | 750 | 1.0574 / 1.4388 | 1.4388 / 1.4388 | 1.4388 / 1.4388 | 1.4388 |
| edn | 100 | 1.0060 / 1.0060 | 1.0060 / 1.0060 | 1.0000 / 1.0050 | 1.0060 |
| edn | 250, 500, 750 | 1.0060 / 1.0060 | 1.0060 / 1.0060 | 1.0060 / 1.0060 | 1.0060 |
| huffbench | all | 1.0037 / 1.0037 | 1.0037 / 1.0037 | 1.0037 / 1.0037 | 1.0037 |
| matmult-int | all | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 |
| nettle-aes | all | 1.1063 / 1.1063 | 1.1063 / 1.1063 | 1.1063 / 1.1063 | 1.1063 |
| nettle-sha256 | all | 1.0285 / 1.0285 | 1.0285 / 1.0285 | 1.0285 / 1.0285 | 1.0285 |
| wikisort | 100 | 1.0000 / 1.0023 | 1.0000 / 1.0023 | 1.0023 / 1.0023 | 1.0023 |
| wikisort | 250, 500, 750 | 1.0000 / 1.0023 | 1.0000 / 1.0023 | 1.0000 / 1.0023 | 1.0023 |

Each column below counts 32 program–cap scenarios. Four had no eligible candidate and spent zero builds. At one build, the revised area policy improved on original merit in four scenarios, tied in 26 and regressed in two. The caps for a given program reuse the same hardware measurements.

| Policy | Scenarios beating stock, 1 / 3 | Reaching oracle, 1 / 3 | Over-budget attempts, 1 / 3 | Feasible slower attempts, 1 / 3 |
|---|---:|---:|---:|---:|
| Frequency | 24 / 28 | 24 / 29 | 0 / 6 | 4 / 17 |
| Original merit | 24 / 28 | 24 / 29 | 0 / 5 | 4 / 17 |
| Cycle tie-break | 21 / 28 | 25 / 32 | 3 / 5 | 4 / 18 |
| Revised area + cycle | 23 / 28 | 27 / 31 | 1 / 2 | 4 / 19 |

**What changed the decision.** The rewriter and stock trace establish the dynamic fusions. Within the original merit ties the cycle-aware ranker estimates how many cycles each fusion removes on the configured CPU. Its estimate exactly matched measured cycle savings in 68 of 70 rows. The remaining two involved register shifts with unknown shift amounts. For CRC32, `mul(in0,addi(lui(1103515648),-403))` reduced 22,461,391 cycles to 15,324,111. The clock fell from 61.48 to 60.35 MHz, reducing 1.4658× cycle-only to 1.4388× timing-adjusted. The original first pick at +750 left **0.3814×** on the table. At +500, opening the multiply leaves **0.0661×** on the table with one attempt.

The area change uses a frozen, benchmark-held-out structural isolated-area prediction and a median integration overhead from other distinct cores. All formulas in the target program inventory and their build IDs are excluded from overhead calibration. The CRC32 multiplier prediction rose from 30 to about 300 integrated LUT4. The actual delta was +624. The revised estimate for an EDN core was about +121 against a measured +93 and displaced its best candidate at +100. Across the 69 rows with predictions, the revised screen had five false rejects at +100, none at +250, two false accepts at +500 and no mistakes at +750. The original point had two false accepts at each of the three smaller caps and zero false rejects. An unknown point remains eligible. The screen deprioritizes overshoots. Both predictor and overhead changed together. [Per-candidate predictions and measurements](points.json) · [Training pairs by evaluation fold](folds.json)

**Limits of the archive.** The matched placement revision has 135/348 entries with zero executed sites. A later rewriter yields the previously reported 123/348 while retaining the old hardware receipts. There are 309 distinct formulas. The measured 70 entries cover seven programs, 60 cores and nine cross-program reused cores. The eighth program has an empty shortlist. Of 68 rows with published cycle-only speedup above 1.0, 24 fell below 1.0 after routing. All shortlist builds verified. See the earlier report for per-program measurements, isolated and integrated target definitions, the 69/70 frozen prediction join, zero masked-multiply pattern matches and its revision limitation. [Original archive report](../pace-hardware-selection/README.md) · [Complete identity and reuse inventory](../pace-hardware-selection/inventory.json)

## Fresh PACE measurements on qrduino

At the frozen **+250 LUT4** cap, the frequency and original area-guided policies requested the same three candidates in the same order. Both revised shadow policies also selected this order before any of the three hardware outcomes were available. The first instruction won at both one and three builds. All three fit. The other seven shortlist members have no PACE measurement, so the best measured pick is a lower bound on the ten-candidate oracle. QR encoding was outside the archive hardware replay but participated in an earlier isolated-area policy study. This is one family replication. [Ordered requests](native/requests.json) · [124 placement records](native/placement.csv) · [Pilot decision history](native/pilot.json)

| Build | Program or formula | Extra LUT4 | Verilator cycles | Median MHz, 10 routes | Cycle only | Timing-adjusted |
|---:|---|---:|---:|---:|---:|---:|
| Stock | qrduino | 0 | 13,726,360 | 62.92 | 1.0000× | 1.0000× |
| 1 | `andi(sra(in0,in1),1)` | +73 | 13,191,525 | 61.91 | 1.0405× | **1.0239×** |
| 2 | `andi(addi(in0,1),255)` | +55 | 13,659,620 | 57.26 | 1.0049× | 0.9146× |
| 3 | `add(in0,srli(andi(in1,255),3))` | +82 | 13,542,040 | 57.81 | 1.0136× | 0.9313× |

Spike retired **2,774,781** stock instructions in the measurement window by the repository’s counter convention. Verilator reproduced that count. Fusions removed 132,465, 66,740 and 46,080 retired instructions respectively. The marked images were byte-identical to the local stock image, each stock image ran unchanged on its modified CPU, and all three fused programs produced the expected exit word. Each core passed its 1,185 micro-checks and illegal-encoding tests. The independent archived smoke passed 1,124 RTL/reference comparisons and mapped to 30 isolated LUT4. Every reported core used the same HX8K-CT256, 12 MHz constraint, frozen pins and seeds 1–10. Each speedup uses the clamped ratio of median routed clocks and the local stock clock at the precision stored by the repository’s baseline writer. [Semantic smoke](native/smoke.json) · [Stock and three engine reports, route reports, simulation receipts and build logs](native/evidence.tar.gz)

**Clock and cycle loss.** Clock degradation erased both smaller cycle wins. The largest drop was 0.0903× on build two. None of its ten reported critical arcs traversed the custom datapath. For the winning instruction, a post-measurement diagnostic traced the shift amount at its 18 executed sites using only the unmodified program. The uniform model predicted 927,255 cycles saved. Every actual shift was by 0–7 bits. Substituting the stock trace distribution gave **534,835** cycles saved, exactly the measured reduction. This diagnoses the cost error on a known case. It gives no additional selection win. [Shift histogram and cycle predictions](native/shift-profile.json)

**Compute accounting.** The existing free ICE CPU allocation queued for 3 seconds. The pilot queued for zero additional seconds. Three candidate builds, including 30 single-thread routes, completed in **332.83 s elapsed** with at most two workers, **503.73 summed worker-wall seconds** and **520.08 worker CPU seconds**. The common stock build took 156.66 s in a separate invocation and smoke took 8.93 s. Preparation after stock took 79.23 s, including Spike and the placement checks. These durations measure local throughput. There was no matched serial or other-host timing run, and the fresh family produced a policy tie. [Pilot accounting](native/pilot.json) · [Allocation and tools](native/environment.json)

**Next change.** Give constant multipliers a more reliable integrated-area estimate by invoking a same-tool isolated LUT mapping for this operation class before allocating a full routed-core build, and adding integration overhead calibrated on other cores. The archived CRC32 measurement was 574 isolated LUT4 and +624 integrated, while the revised point was about +300. This is a proposal for a separately budgeted screen. Freeze it before another program, charge its elapsed and CPU time, and compare best feasible one-build speedup at the same cap. The archive check is to pass CRC32 at +750, avoid wasting the +500 build, and retain already successful decisions on other cores. Independent evidence requires a gain over frequency at matched total compute or fewer integrated builds for the same measured speedup.

## Reproduction

The original hardware artifacts are at `668c368f707ba41241d8982ba57c851bc6d18e4f`. The requested branch, checkpoint and roadmap remain unavailable. The user explicitly authorized this substitute for native measurements. The two policy changes were declared at `03cf9c1d`. The hardware adapter, environment, stock baseline, program placement and complete ordered requests were committed at `82f11c3850b744a048a2207178cd9e3a78761565` before candidate measurements. The earlier archive checkpoint preserves the original deployable policy and hindsight comparison. All commands below run from a full clone with the October 13 history.

```bash
python3 scripts/replay_hardware_shortlist.py --output /tmp/isaforge-original-replay
python3 scripts/replay_cycle_selection.py replay --output /tmp/isaforge-cycle-replay
python3 -m pytest -q tests/test_tracing.py tests/test_candidates.py tests/test_hardware_shortlist_replay.py tests/test_cycle_selection.py tests/test_qrduino_pilot.py
```

For a native reproduction, use a fresh scratch checkout with the pinned Embench submodule and a separate durable output directory. Set up the free CPU allocation, Python 3.11, pinned Spike, xPack, OSS CAD Suite and the single-worker Verilator wrapper specified in the manifest. These commands execute the primary measurement protocol. The PACE compiler wrapper gives xPack a clean environment and puts its own binutils first. Smoke validation uses the archived isolated RTL hash, ISA reference vectors and actual LUT mapping. The baseline cross-check compares both native stock programs with Spike, including an exact one-word startup difference in the flat images. The measurement driver charges every physical attempt on launch and shares results between policies. [Frozen program specification](../pace-hardware-selection/pilot-spec.json) · [PACE tool versions, executable hashes, wrappers and Slurm receipt](native/environment.json)

```bash
work=$(mktemp -d)
git archive HEAD Makefile hw src benchmarks/embench-hooks.c | tar -x -C "$work"
git clone https://github.com/embench/embench-iot "$work/benchmarks/embench"
git -C "$work/benchmarks/embench" checkout 0466a18e4f6b47e19598d7c6ba72916d54b68f65
out=$(mktemp -d "$PWD/generated-qrduino-receipts-XXXXXX")
python3 scripts/run_qrduino_pilot.py smoke --work "$work" --output "$out"
python3 scripts/run_qrduino_pilot.py prepare --work "$work" --output "$out"
python3 scripts/run_qrduino_pilot.py measure --work "$work" --output "$out"
```

The optional shift diagnostic reads the stock ELF and commit stream. It requires a single input-dependent register shift in a fully placeable formula with nonoverlapping sites. The compressed historical trace digest and the PACE uncompressed trace digest refer to different encodings. The QR ELF digest also differs between compiler hosts. Source hashes, region counters and the complete inventory including block addresses, dynamic counts, symbols and overlaps matched. The CRC32 uncompressed trace matched the archived digest exactly. The PACE stock core used 2,439 LUT4 and achieved a 62.92 MHz median compared with the archived 61.48 MHz. Each candidate uses the local stock baseline under the repository’s timing rule. [Source, trace, ELF, cycle and routing receipts](native/stock.json)

```bash
spike --isa=rv32im_zicntr -m16 --log-commits --log="$work/qr-commits.log" "$work/generated/programs/qrduino.elf"
python3 scripts/profile_fusion_shifts.py --commits "$work/qr-commits.log" \
  --candidates "$work/generated/candidates/qrduino.json" --placement "$out/placement.csv" \
  --program qrduino --formula 'andi(sra(in0,in1),1)' --output "$out/shift-profile.json"
```
