# A faster SHA-256 instruction on the PACE CPU node

At a budget of +250 integrated LUT4 and one candidate build per policy, bounded one-input discovery selected the full SHA-256 Sum1 function. It achieved **1.2430×** measured timing-adjusted program speedup at **+79 LUT4**. The incumbent fragment used the same area and scored 0.9983×, giving its policy **1.0000×** with the free stock fallback. SHA-256 informed development of the search bound. This is a matched development-workload comparison with two distinct candidate builds and one common baseline. [Frozen protocol](protocol.json) · [Independent validation](measurement/validation.json)

| PicoRV32 core | Program cycles | Integrated LUT4 (delta) | Median routed MHz | Cycle-only speedup | Timing-adjusted speedup | Best verified feasible |
|---|---:|---:|---:|---:|---:|---:|
| Stock | 20,276,586 | 2,439 (+0) | 62.9159 | 1.0000× | 1.0000× | 1.0000× |
| Four-operation incumbent | 19,060,586 | 2,518 (+79) | 59.0406 | 1.0638× | 0.9983× | 1.0000× |
| Eleven-operation Sum1 | 16,202,986 | 2,518 (+79) | 62.4911 | 1.2514× | **1.2430×** | **1.2430×** |

All three cores used `ENABLE_MUL=1`, `ENABLE_DIV=1`, `ENABLE_FAST_MUL=0` and iterative shifts. Each singleton used the registered five-cycle PCPI interface. Verilator measured program cycles and checked output. Yosys measured integrated LUT4, and nextpnr routed the iCE40 HX8K-CT256 using the same pins, 12 MHz constraint and seeds 1–10. The score multiplies cycle speedup by the ratio of the median clocks, capped at one. Using the older rounded-stock convention gives 1.2429× and 0.9982×. The older archive's 1.0285× incumbent used a different stock clock. [Measurement and build logs](measurement/README.md) · [Raw reports and netlists](measurement/raw-evidence.tar.xz)

**Where the gain came from.** Both substitutions executed 60,800 times across 24 sites. Sum1 removed 4,073,600 cycles and the incumbent removed 1,216,000, matching the pre-build cycle estimates. Clock degradation cost Sum1 0.0084× and the incumbent 0.0655× against their cycle-only scores. Sum1 beat stock in all ten matched single-seed diagnostics (1.104–1.251×). The incumbent beat stock in four of ten. Neither candidate failed the area cap. Sum1 implements the semantics of the standard RISC-V `sha256sum1` operation via the project's custom encoding. [Discovery receipt](../selection-iterations/sha256/README.md) · [RISC-V specification](https://docs.riscv.org/reference/isa/v20240411/unpriv/scalar-crypto.html)

The live staged selector now accepts the same stock CSV as the routing gate through `rank-next --stock-baseline`. This prevents an incorrect build decision that cycle checks alone would miss. The older and PACE baselines had identical stock cycles. Combining the PACE fragment with the old stock clock would assign it **1.0216×** and promote it above stock. The matched result is **0.9983×**. The selector checks the stock clock and recomputes the score from the measured cycles and ten candidate clocks. [Usage and receipt format](../selection-iterations/headroom/README.md) · [Regression case](../../tests/test_selection_headroom.py)

**What the model contributed.** The frozen SHA-excluded structural area model estimated +64.82 and +85.65 integrated LUT4 for the incumbent and Sum1. It admitted both at +250. Ranking the pair by estimated cycles alone also selected Sum1. The build allowance was equal and this comparison establishes zero additional build savings from ML. Frozen release descriptors cover the incumbent. Sum1 has no retained release vector. An independently validated Linux extractor now gives a base-forest estimate of 34.86 isolated LUT4 for Sum1. [Feature provenance and model replay](model/README.md)

**What further area-model work changed.** On the PACE CPU, the production forest reproduced all 32 arithmetic-stress predictions from frozen inputs. Generating fresh descriptors with the October Linux suite reproduced only 2 of 15 control vectors. The base forest's largest point difference was 27.17 isolated LUT4. Rebuilding the descriptor tool from the original source revision recovered exact agreement on all 15 controls and all 67 comparable formulas in the extended SHA inventory. An independent estimator constructs one LUT4 per distinct output function of up to four input bits for formulas it can prove affine. Its estimate equaled the archived mapped area on all 107 covered rows among 339, including the 32-LUT4 SHA fragment. Both SHA instructions have a 32-LUT4 construction. Using these estimates in the existing selector changed zero of 64 attempts-and-budget scenarios. Neither result justifies a larger synthetic training run for this workload. [Linux controls and software environment](portable-inference/README.md) · [Affine estimator and decision replay](affine-area/README.md)

## Can the selector spend fewer builds?

On the measured shortlist, a frozen uncertainty model found the best feasible clock-adjusted outcome in all 32 three-request program–cap cases using 53 requests. The fixed ordering needed 84 requests for the same endpoints. Both used 53 integrated maps and 477 seed routes because the existing evaluator could stop early after simulation. A simpler area cutoff matched the uncertainty model on the four declared budgets and avoided its CRC32 regression at intermediate caps. The cutoff is now available in the live selector. [Per-program replay, stage costs and live command](build-acquisition/README.md)

On the free CPU node, one shared 512-byte table also moved the QRduino stock-software baseline to **1.04458×** relative to the original program, exceeding the original pilot hardware’s **1.0239×**. The firmware grew by 384 bytes and all four buffers matched for all six QR frames. This changes the performance target for the next instruction. [Paired QR software and output verification](build-acquisition/qr-triangular-table.md)

## Comparing the SHA result with published work

For isolated area, ISAForge already has a matched research comparison. On the same 192 synthetic circuits, trained on the same 1,665 examples, the base forest had a mean absolute error of 32.16 LUT4 and the project's FPGA adaptation of MasterRTL had 61.47. That comparison measures isolated-area accuracy. The studies below measure whole-program execution time under different instruction and processor budgets. [Matched estimator benchmark](../../README.md#results)

| Study | SHA-256 custom instructions allowed | Program result and measurement |
|---|---|---|
| ISAForge on PACE | One selected instruction, up to two inputs and one output, +250 LUT4 | 1.2430× for Sum1. Simulated program cycles and ten-seed post-route median clock on iCE40. |
| CIDRE, Table I | Eight instructions, two inputs and one output | 1.87× estimated execution time on SHA-256. With three inputs and two outputs the paper reports 2.37×. The timing comes from 32/28 nm ASIC synthesis and the cycle model assumes CPI of one. [CIDRE](https://arxiv.org/html/2509.15782v1) |
| OpenASIP 2.0, Fig. 6–7 | A manually chosen instruction set including all four SHA sum and sigma operations | 49% lower SHA runtime, about 1.96×, on a three-stage core. The authors combined RTL simulation cycles with 28 nm ASIC synthesis clocks. [OpenASIP 2.0](https://zenodo.org/records/6670559/files/OpenASIP_RISC_V_ASAP_2022_.pdf) |

The stock ISAForge trace lets us check how much the singleton constraint can matter on the same local binary. The rewriter jointly placed Sum1, Sum0 and small sigma1 and verified the marked image against stock. Their estimated savings total 9,919,900 of 20,276,586 stock cycles. Holding the clock at stock projects **1.958×** for that three-instruction set. Its actual cycles, integrated area and routed clock are unknown. This gives a concrete explanation for a possible gap without attributing it to training data or claiming parity with either paper. The one-instruction comparison above remains the measured result. [Joint placement records](../selection-iterations/sha256/sigma.json) · [Singleton measurement](measurement/validation.json)

## How the CPU node was used

The existing ICE OnDemand allocation was Slurm job **7241215** on `pace-cpu`, account `ece`, QOS `coe-ice`. Slurm reserved **12 CPUs and 60 GB**. The hardware measurement used **one pinned Xeon Gold 6226 CPU**, ran serially from node-local scratch and added zero queue time. The allocation itself queued for one second. A second CPU handled independent stock diagnostics. No GPU was allocated. [Allocation receipt](allocation.json) · [PACE services](https://pace.gatech.edu/participation/)

| Hardware measurement | Summed stage wall, seconds | Worker CPU, seconds |
|---|---:|---:|
| Stock | 243.32 | 240.77 |
| Incumbent | 281.66 | 278.24 |
| Sum1 | 288.01 | 284.94 |
| **Total** | **812.99** | **803.95** |

The driver took **813.57 seconds elapsed**. Thirty single-thread routes accounted for **692.37 seconds** of stage wall time. Tool provisioning, discovery research and a separate archived smoke check are outside these hardware timings. The smoke matched the earlier 30 isolated LUT4 and all 1,124 RTL comparisons. There is no matched cross-host runtime comparison. [Tool hashes](setup/tools.json) · [Smoke receipt](setup/smoke.json) · [Stage timings](measurement/measurement.json)

## CPU discovery optimization and transfer checks

**Can the better first pick save a hardware build?** In a replay of the existing staged evaluator, choosing Sum1 first established a verified 1.2430× incumbent. After the other candidate's simulation, its 1.0638× best possible score at stock clock could no longer improve the decision. The evaluator stopped before mapping. In reverse order it needed both mappings and all 20 candidate routes. Both orders spent two candidate attempts and retained Sum1. The common stock build was identical. The skipped stages accounted for **248.85 seconds of measured stage wall time** and **246.21 worker CPU seconds** in the exhaustive trial. The stage replay used no new FPGA builds. Its 30.6% saving including stock is an attributed cost, with no separate measurement of elapsed time for the alternative schedule. [Gate replay](measurement/gate-replay.json) · [Executable diagnostic](../../scripts/pace-sha256/replay_gate.py)

The normal finder can supplement the existing five-operation search with one-input dependency groups of up to 11 operations. Both extraction and hardware reconciliation consume the same option. A per-block index of which instructions read each value avoids rescanning the block for every candidate. On one pinned PACE CPU we ran reference, indexed, indexed, reference, using identical stock binaries and traces. Time covers candidate extraction after decoding. Each complete candidate inventory, including site identities and rankings, matched by hash across all four runs. [Implementation](../../src/candidates.py) · [Timing and hashes](discovery/timing.json)

| Program | Formulas with size ≤5 | With unary supplement | Best estimated saved cycles, before → after supplement | Mean extraction wall, before → after indexing, with supplement |
|---|---:|---:|---:|---:|
| SHA-256 | 67 | 75 | 1,216,000 → 4,073,600 | **44.64 → 3.43 s** |
| PicoJPEG | 125 | 125 | 2,644,992 → 2,644,992 | 0.104 → 0.057 s |
| SGLIB | 23 | 23 | 306,240 → 306,240 | 0.011 → 0.010 s |

The SHA-256 extraction improved **13.0×** in this paired CPU timing. PicoJPEG and SGLIB gained no formulas. The separate capped two-input search added 48 formulas on SHA-256 and three on SGLIB and changed none of the three first picks by estimated cycles. It stays experimental. Many SHA-256 roots reached its state cap. A separate software optimization folded two dependent immediate additions in PicoJPEG, verified the expected RGB output and lowered stock cycles from 18,859,727 to 18,856,559 (**1.000168×**, zero extra LUT4). [Control inventories](discovery/controls.json) · [Two-input search](research/two-input-cuts.md) · [PicoJPEG receipt](software/picojpeg-addi-fold.json)

## Searching the full inventory on the CPU node

A replay of all 348 original program–candidate memberships found executed placements for 41 previously excluded entries by proving equivalent operand bindings. Wider selection changed six first requests across 32 program–cap combinations. At +500 LUT4 on original CRC32, the frozen forest avoided a +690 core and chose a verified 1.0661× instruction on the first build. New stock-software controls reached **1.1666× on matmult-int**, **1.04768× on WikiSort** and **1.03970× on Cubic**, all at zero extra LUT4. On matmult-int the same serial multiplier prepared for EDN passed functional verification. Its integrated area and timing-adjusted program gain remain unmeasured. [Full inventory and decision losses](open-inventory/README.md) · [Matmult-int measurement](software/matmult-two-column.md) · [WikiSort measurement](software/wikisort-divmask.md) · [Cubic transfer](cubic/quad-mask.md)

## EDN software changes the next build decision

A five-way FIR unroll on the existing stock PicoRV32 reduced measured program cycles from **34,823,302 to 32,912,956**, a **1.0580×** gain at zero extra LUT4. The faster software beats every archived EDN singleton at all four area caps. The signed-16 serial multiplier is still the highest-priority EDN hardware experiment at +250. Its measured 136-LUT standalone circuit and certified executions justify a build request. The custom Spike verified 546,273 timed operations on the faster FIR-unrolled firmware. Modeled cycles project 1.4606× over that faster software at stock frequency. The integrated area, cycles and routed clock remain open. [Functional validation](software/edn-fir-serial-spike.md) · [Software result and independent decision replay](software/edn-fir-unroll.md) · [Frozen singleton and CPU preflight](narrow-multiply/README.md)

## Which experiment merits another build?

On AHA-Mont64, a software-only rewrite reached **1.0534× at zero extra LUT4** on the retained stock CPU. The +49 LUT4 singleton can serve 487,296 timed operations after the compiler captures both inputs before either is overwritten. The revised firmware passed Spike and projects **1.3708× over optimized software**. Its integrated cycles are pending. Among the seven nonempty archived shortlists, only Nettle-AES changed its first-three order. The newly promoted AES candidate has a modeled stock-clock ceiling of 1.0854×. Its first pick already measured 1.1063× at +76 LUT4. [Eight-program comparison and CPU replay](early-capture/README.md) · [AHA stock and original two-slot measurements](semantic-reuse/README.md)

The optional register-shift headroom rule removed EDN's second attempt at three caps while preserving its 1.0060× result. In the 32 three-attempt scenarios, the bounded adaptive policy reached the same verified endpoints in 64 attempts versus 67. Both still needed 64 integrated maps and 494 routes with the exact staged evaluator. Fresh stock-only traces corrected estimated savings from 927,255 to 534,835 cycles for qrduino, from 111,360 to 105,792 for EDN and from 2,464 to 1,144 for Huffbench. Each matched the previous custom-core measurement. The fixed ordering had no first- or first-three request sensitive to operand profiling in the 35 public scenarios examined. [Stock shift decisions and stage costs](stock-shifts/README.md)

Cubic had a promising stock-clock projection before placement (1.0404×). A fresh stock trace showed that 586 of its 587 site memberships were in linked library code outside the assembly rewriter's reach. The one eligible application instruction would save an estimated **30 of 45,093,132 cycles**. Recompiling the exact soft-float library member exposed eight more sites for a different singleton. The rewritten program passed its output verifier and retired **78,720 fewer instructions** in Spike. The eight sites project **865,920** fewer PicoRV32 cycles at stock clock. Its actual routed performance on Cubic remains unknown. The opt-in placement rule recovered seven more candidate memberships in the library. Frequency and the cycle-aware ranker then chose different first instructions at +250 LUT4. Both passed Cubic’s verifier and removed exactly 78,720 retired instructions. Their projected cycle savings differ by 314,880. The qualification and software tests spent zero FPGA builds. [Cubic qualification](cubic/README.md) · [Executed library sites](cubic/source-rewrite.md)

Cross-program reuse can reduce the physical hardware work in a staged selection campaign. The original 70 shortlist entries already shared 60 cores. In a replay with one cold cache per cap and allowance, processing programs in lexical order, the bounded three-attempt policy used **53 maps and 415 seed routes** across the four caps. Resetting the cache for each program used **64 maps and 494 seed routes**. Both cases needed 64 program simulations and retained identical best verified speedups. The archive shares a receipt per physical core. Program cycles and output checks are specific to each program. These are replayed stage counts. Run `python scripts/pace-research/core_reuse_audit.py` to reproduce them. [Per-cap reuse and provenance](core-reuse.json)

**CRC32 now has a faster zero-LUT baseline.** Compiling two unchanged sources together reduced measured stock cycles from 22,461,391 to 15,852,102 (**1.4169×**) at the same clock. Both images reproduced all 174,080 CRC lookup indices in order. The old +624 LUT4 instruction's 1.4388× leaves only a 1.54% lead over the new software option. Re-running the finder on the optimized binary gives ten formulas and misses the still-hot multiply, whose constant GCC moved outside the loop. A static check recovered the multiply and paired Spike runs verified the one-word replacement across 2,280,000 commits. It saves zero retired instructions while projecting 6,092,800 fewer cycles. Given +750 LUT4 and one build, cycle-first spends it on that multiply and frequency spends it on a scaled-byte add. The new head-to-head is frozen and hardware outcomes are pending. [Software baseline](software/crc32-joint.md) · [Functional check and build decision](software/crc32-invariant-multiply.md)

The earlier frozen CRC32 comparison on the original firmware remains a distinct question. One previously rejected expression removed 696,320 retired instructions in a verified Spike run. At +750 LUT4 its projected 1.5347× can be tested against a measured 1.4388× archived reference. Completing the only missing frozen-model descriptor across all 17 candidates predicted +650.85 integrated LUT4. The same core historically measured +653. That one prediction prevented three over-budget first requests at the lower caps and preserved the first request at +750. No new integrated builds were spent. [CRC32 measurements and ranking](retained-crc32.md) · [Frozen matched comparison](crc32-next.json)

On the original 70-entry hardware shortlist, cache-only base217 reached the oracle in 28/32 program–cap cases after one attempt and 32/32 within three. The existing resource predictor reached 27/32 and 31/32. WikiSort lost a 0.0023× first-build gain at +100, and 53 of the 69 cached memberships matched training formulas. [Per-program results and limits](base217-shortlist.md)

After the zero-LUT WikiSort edit, re-extracting on the verified edited binary recovered 49 surviving source-site memberships with the same counts. At +500 the frozen forest keeps the historically +624 multiply out of the first three requests. Its first candidate saves only 16,000 projected cycles on 6,797,371 measured stock cycles. [WikiSort after software optimization](software/wikisort-after-software.md)

The CPU ranker accepts repeated caps and build allowances. In four alternating comparisons, eight individually verified decisions took a median 5.54 s on one PACE CPU; the combined invocation returned the identical eight records in 0.69 s. This saves ranking overhead without changing predicted or measured program speedup. [Timing receipt](mixed-rank-grid-timing.json)

A direct test of cycle-first versus retired-first with the same frozen base217 points changed **zero of 64 archived verified endpoints**, including the sole different first request on WikiSort. CRC32’s gain at +750 over unscreened frequency survived every matched five-seed subset. Joining translation units on WikiSort produced only a 0.197% stock-cycle gain and exposed no comparable invariant multiply. [Policy replay, seed sensitivity and transfer](cycle-first-transfer.md)

SGLIB remains the separate experiment for a policy disagreement at the second build. At +250 LUT4 on SGLIB, frequency and the structural-area policy share the first candidate. On attempt two, frequency requests a multiply estimated at +2,459 LUT4, while the area-guided candidate is estimated at about +77. The follow-up specification fixes the candidates, binary, cap, policies and ten seeds. It charges over-budget attempts and asks whether second-attempt feasibility changes the best timing-adjusted speedup at two attempts. The cheaper alternative's cycle estimate tolerates only a 0.415% clock loss. Even a correct feasibility prediction may leave both policies tied. SGLIB is independent of the SHA hardware comparison and has previous area-model exposure. [Frozen follow-up](sglib-next.json) · [Original pre-build choices](../selection-iterations/workloads/README.md)

On the frozen three-request CRC32 frequency trial at +750, simulating all requests first let the route gate recover the same 1.4388× result with one fewer mapping and ten fewer seed routes. The base217 selector already routed the multiply first. Reusing area and clock from previously requested identical cores changed two WikiSort prefixes and improved zero of 64 verified endpoints. [CPU scheduling and cross-program reuse](route-order-and-reuse.md)

On Huffbench a one-word stock shift-to-add rewrite reached **1.01367× at zero extra LUT4**, ahead of the original shortlist oracle at 1.0037×. EDN gained 1.00075×. Re-running the ordinary finder on the faster firmware recovered the Huffbench winner’s ten sites and changed the formula at EDN’s winning site. [Matched CPU runs and candidate transfer](software/stock-double-and-transfer.md)

On EDN, 15 statically certified sites account for 546,273 one-for-one MUL replacements in the optimized firmware. A serial signed-16 implementation uses 136 explicit standalone LUT4 and 54 flip-flops. At +250 the pre-build policy now requests it first. Its 1.4246× stock-clock projection awaits integrated measurement. [EDN proof, working RTL and prepared firmware](narrow-multiply/README.md)

## Reproduce

Use `make candidates CANDIDATE_UNARY_MAX_SIZE=11` to enable the supplement. Pass that setting to `hw-placeability` for exact placement checks. The hardware runner uses the frozen source commit and performs one candidate build per policy. Its reproduction page covers staging and raw evidence. [Measurement commands](measurement/README.md)

```bash
python3 scripts/validate_cpu_sha256.py | diff -u results/cpu-node-pace/measurement/validation.json -
python3 scripts/pace-research/two_input_cuts.py self-test
python3 scripts/pace-sha256/replay_gate.py | cmp - results/cpu-node-pace/measurement/gate-replay.json
```

The targeted regression run passed 70 tests and 10 subtests covering candidate extraction, software lowering, staged routing, the native receipt validator and stock-workload receipts. The bounded two-input prototype passed 103 exhaustive small-block checks and its state-cap check. The Make target was also exercised by enabling the unary supplement, reusing its inventory and then restoring the original setting.

For the CPU discovery comparison, provision the pinned tools, set `tools` to their directory and `cpu` to one allowed CPU. Run the same command from the reference checkout at `60e73099` and the indexed checkout at `efcfce71`. Compare full inventory hashes before comparing times.

```bash
taskset -c "$cpu" python3 scripts/pace-sha256/check_discovery.py \
  --prefix "$tools/xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-" \
  --embench "$tools/embench-iot-0466a18e4f6b47e19598d7c6ba72916d54b68f65"
```
