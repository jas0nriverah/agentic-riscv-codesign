# ISAForge hardware selection on PACE

**Retrospective shortlist replay.** Both policies found the CRC32 constant multiply on their second build at +750 LUT4, reaching **1.4388×**. At one build both reached 1.0574×. The area-guided policy needed one fewer build to improve WikiSort at +100. It produced the same final speedup as placement-aware frequency at every one- and three-build endpoint.

All performance figures below use the provisional PicoRV32 configuration **ENABLE_MUL=1, ENABLE_DIV=1, FAST_MUL=0**. They measure single-instruction variants using archived Verilator program cycles and nextpnr routed clocks. The zero-cost stock CPU is available in every decision.

## Per-program results

A is placement-aware frequency and B is area-guided merit. Numbers in the attempts column are finder ranks within the named program. A one-build trial takes the first entry. Each nonempty three-build trial spends all three opportunities, even when its best result arrives earlier. Grouped caps have identical endpoint scores. The decision file reports each cap separately, with both policies, ordered candidate IDs and formulas, failures, over-budget attempts, feasible regressions, CPU fallback and oracle gap. [Decisions](decisions.json) · [Measured candidate details](candidates.json)

| Program | Extra LUT4 cap | Attempts in order | Best at 1, A = B | Best at 3, A = B | Shortlist oracle |
|---|---|---|---:|---:|---:|
| aha-mont64 | all four | 1, 2, 3 | 1.1198 | 1.1198 | 1.1198 |
| crc32 | 100, 250, 500 | 6, 4, 5 | 1.0574 | 1.0574 | 1.0661 |
| crc32 | 750 | 6, **4**, 5 | 1.0574 | **1.4388** | **1.4388** |
| edn | all four | 1, 2, 3 | 1.0060 | 1.0060 | 1.0060 |
| huffbench | all four | 1, 2, 3 | 1.0037 | 1.0037 | 1.0037 |
| matmult-int | all four | empty, 0 builds | 1.0000 | 1.0000 | 1.0000 |
| nettle-aes | all four | 1, 2, 3 | 1.1063 | 1.1063 | 1.1063 |
| nettle-sha256 | all four | 1, 2, 5 | 1.0285 | 1.0285 | 1.0285 |
| wikisort | 100 | A 1, 21, **20** · B 1, **20**, 52 | 1.0000 | 1.0023 | 1.0023 |
| wikisort | 250, 500, 750 | 1, 21, **20** | 1.0000 | 1.0023 | 1.0023 |

Across 32 program × cap decisions per allowance, each policy improved on stock in 24 with one build and 28 with three. Each attained the oracle in 24 and 29 respectively, counting the empty pool. At one build each spent 28 opportunities, all within budget, with four feasible regressions. At three builds each spent 84 opportunities. A spent six on over-budget candidates and B spent five. Both spent 17 on feasible regressions. All opened builds verified. These counts include the same candidate across multiple cap scenarios. The original hardware expense was 60 distinct shortlist builds.

## What the selection decision lost

| Cause | Measured consequence |
|---|---|
| Placement | 135 of 348 entries had zero executed fusible sites under the measured rewriter, falling to 123 under a later revision. In matmult-int the sole formula was a linker-filled address constant. Its removal leaves stock as the best available choice at all caps. The post-filter shortlist cannot estimate the benefit of an improved rewriter for the 123. |
| Area proxy | The 69 matched rows had **2, 2, 2, 0** false accepts at +100, +250, +500, +750, and zero false rejects at each cap. Actual fit counts were 63, 65, 65, 67. One prediction was missing. On CRC32 at the three smaller caps, skipping verified over-budget candidates for free, keeping exactly the same ordering, would raise the three-build result from 1.0574× to 1.0661×. This 0.0087× counterfactual isolates the price of the wasted opportunity. |
| Ranking by instructions saved | On CRC32, finder ranks 3–6 each save **348,160 retired instructions**. At +750 the lexical first pick saves 1,218,560 cycles, while the multiply saves **7,137,280**. The first-pick gap is **0.3814×**. Both candidates fit and both pass B’s area screen. The payoff of removing the sequential multiply resolves a tie that frequency cannot distinguish. |
| Routed clock | 24 of the 68 published cycle-only improvements fell below stock after routing. At +750 the CRC32 winner’s cycle-only gain of 1.4658× became 1.4388×, a 0.0270× reduction. On WikiSort, rank 1 uses +51 LUT4 and takes 6,896,336 cycles against 6,916,129 stock. Its 60.43 MHz clock turns 1.0029× into **0.9857×**. Both policies keep stock after that first build. |
| Shortlist coverage | Seven programs have a feasible improvement even at +100. The eighth has no eligible entry. Measuring ten selected candidates per nonempty program bounds the oracle only within this shortlist. The remaining placeable candidates lack comparable single-slot outcomes in this replay. |

The CRC32 winner is `mul(in0,addi(lui(1103515648),-403))`, build `8157fa297620`. It uses 3,063 integrated LUT4 against 2,439 stock, a **+624** delta. It takes **15,324,111** cycles against **22,461,391**, at **60.35 MHz** against **61.48 MHz** stock. The frozen CRC32-fold prediction was **30.15 isolated LUT4**. A separate post-hoc lookup of the original isolated synthesis gives **574 measured isolated LUT4**. For this formula, the 593.85-LUT difference between the point prediction and integrated delta comprises 543.85 LUT4 of isolated underprediction and 50 LUT4 between isolated cost and integrated delta under the two synthesis protocols. The last difference includes tool-version and integration effects. A same-tool isolated/integrated pair would be needed to separate them. The replay never supplies the 574-LUT measurement to a policy.

**Next change.** Replace the instruction-count tie-break with predicted cycles saved per executed site using PicoRV32 opcode latencies, shift counts and the PCPI handshake. Keep area treatment and build budgets fixed. On this archive, the diagnostic target is finding the feasible CRC32 multiply on build one at +750. To demonstrate transfer, freeze the cost rule before seeing a new program’s results and compare best verified one-build timing-adjusted speedup and over-budget attempts on matched cores. A change in isolated prediction MAE does not measure that outcome.

## Evidence and replay rules

The hardware source is `668c368f707ba41241d8982ba57c851bc6d18e4f` (available main). The requested remote branch `final-optmizations` was absent. Git could not resolve `5619dc36`, and the checkout lacks `docs/final-optimizations.md`, `docs/research-window.json` and `results/training-support-audit/summary.json`. Archive inputs were read in place. Only the separate PACE work branch contains the replay outputs.

- The 348 entries span **8 programs, 309 canonical formulas, 213 entries with executed sites and 1,281 executed site memberships**. Summing memberships across formulas can count overlapping code. The 70 measured rows cover 7 programs, 446 executed site memberships and 60 distinct single-slot cores. Of the 309 formulas, 34 occur in multiple programs. Nine formulas share builds across programs within the shortlist. For example `add(in0,slli(in1,2))` serves CRC32, Huffbench and nettle-aes. Program-specific candidate IDs hash compact JSON with the program and canonical formula. The build ID hashes the one-element formula list. Every sweep row is reconciled to its build receipt and stock baseline. [Program counts and complete reuse lists](inventory.json)
- The previously reported **123/348** is reproducible at commit `e05d0d9a5a260aa99ff7a3caf51adbbcb96939ad` on the project-cleanup lineage. The rewriter began ignoring writes by chain members removed during root placement. That revision has 225 eligible entries and 1,320 executed site memberships, but the committed hardware sweep is byte-identical to the older one. Reconstructing its top ten would replace eight program–candidate memberships. Even within the original measured rows, nettle-aes rank 9 changes from 129,792 expected saved instructions to 162,240. Mixing those inputs would attribute older cycles to a different rewrite. [Revision cross-check](placement-crosscheck.json)
- None of the inventory’s ten distinct multiply-containing formulas includes an explicit AND or ANDI mask. This is consistent with zero activations of an exact masked-multiply pattern. The missing revision prevents executing its current specialist predicate. The ten formulas are enumerated for comparison. [Inventory](inventory.json)
- The CSV has 68 cycle-only scores strictly above 1.0000. Raw cycle counts give 70 because two Huffbench constants save 11 and 22 cycles in an 8,638,203-cycle run. Both CSV scores round to 1.0000. The 24 reversals agree under either denominator.
- The top-ten shortlist is reconstructed **before opening outcomes** from archive finder order and strictly positive executed placement. A ranks each program’s singletons by descending `placeable_saved`, the per-program form of the repository’s summed placement-aware frequency rule. Conflicts between members do not apply to a single-slot build. B adapts `predicted_area_feasible_merit` by applying its isolated point estimate directly to the integrated cap and using placeable savings as merit. Predicted fits and missing predictions are ranked by merit. Overshoots follow by ascending excess then descending merit. Both rules break any remaining tie by ascending canonical formula. Relative to the original isolated policy, this specifies a common lexical tie-break and a missing-prediction fallback. Neither order changes during a trial.
- B’s prediction source is the October 13 nested leave-one-benchmark-out report at `225b9d9fa5f0114a120e5e23bb08566cc181d994`, an ancestor of the hardware checkout. The folds excluded formulas shared with the target program. All 339 source rows have verified canonical formula, candidate ID and isolated Verilog SHA-256 regenerated by the hardware generator. The isolated target used default iCE40 mapping without DSPs. This joins **69/70 rows and 59/60 cores**. One nettle-aes formula, `add(in0,slli(addi(andi(srli(in1,16),255),576),2))`, lacks that prediction. Its row remains in both policies. Its measured delta was +75. Different programs can legitimately have different out-of-fold predictions for the same core. No conversion or predictor was fitted here.
- The archive’s `frequency-budget` reads measured singleton LUT deltas. Its set `oracle` also reads measured cycle savings and clocks. The 18 experiment rows include multi-slot builds. The published rank check ranks finder savings against cycles without an integrated cap or clock objective. None of those outcome columns enters A or B. C, the hindsight oracle, selects the best verified feasible measured speedup on the identical pool after replay. Equal results use the common lexical tie-break and stock wins a tie at 1.0.
- Integrated area is modified CPU `SB_LUT4` minus the matched stock count. Each score uses `(stock_cycles / fused_cycles) × min(1, fused_median_MHz / stock_median_MHz)`. The source reports four decimals and the replay checks against the archived periods and clocks within their printed precision. Baseline/engine comparisons use iCE40 HX8K-CT256, frozen pins, a 12 MHz constraint and nextpnr seeds 1–10. Spike stock retired-instruction counts are a separate check. The archive reports a provisional sequential multiplier.

## PACE checkpoint

The existing ICE OnDemand CPU allocation, job 7180501, supplied 12 CPUs and 60 GB on `ice-bw-cpu`, account `ece`. Its queue delay was 3 seconds. The replay had zero additional queue delay. Wall and process CPU times for one invocation are in the environment manifest. Native worker time was zero. PACE describes ICE as its instructional cluster with OnDemand access. [Environment, versions, hashes and Slurm receipt](environment.json) · [PACE ICE documentation](https://pace.gatech.edu/ice-cluster/)

The native smoke, PACE stock baseline and prospective candidate measurements are pending. In addition to the missing revision, the session had no RISC-V GCC, Spike, Verilator, Yosys or nextpnr-ice40 on PATH or exposed through the checked module catalog. The archived smoke’s Verilog hash and software reference outputs were checked. Its 30 isolated LUT4 are an archived expectation. There is no PACE native recount, verified PACE Fmax or matched throughput comparison.

The frozen pilot specifies **qrduino**, +250 extra LUT4, three attempts per policy, at most six distinct candidate builds plus smoke and stock, ten routing seeds and at most two native workers. The allowlist pins all 124 program/formula identities and the pre-build prediction file. The archived hardware engine needs qrduino program support and a pre-build placement pass to resolve the attempted subset. All 19 programs in pinned Embench had earlier area studies, including a final policy test on qrduino. This would be a **family replication** outside the seven measured hardware shortlists. No timings, failures or favorable picks were imputed. [Frozen protocol and unmeasured fields](pilot-spec.json)

From a full Git clone containing the October 13 ancestor and the project-cleanup revision, run the following at repository root. Python 3.11 uses only the standard library.

```sh
python3 scripts/replay_hardware_shortlist.py --compare-placement e05d0d9a5a260aa99ff7a3caf51adbbcb96939ad
python3 tests/test_hardware_shortlist_replay.py -v
```

The tests change unopened outcomes, enforce build charging and CPU fallback, and regenerate the decision artifacts byte for byte. [Test results](tests.txt)
