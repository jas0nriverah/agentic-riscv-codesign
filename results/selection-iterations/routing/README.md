# Stop uncompetitive single-program routes

On the original three-attempt requests, the staged evaluator can recover all 32 published endpoints with 53 mappings and 476 seed routes. Exhaustive evaluation used 84 mappings and 840 seed routes across these scenarios. The candidates and their order stay fixed. This saves 31 integrated mappings (37%) and 364 seed routes (43%). Each selected candidate is still charged as an attempt and requires a simulation. Each scenario starts with an empty cache, so these totals are repeated decision costs rather than a count of physical builds that took place. [Protocol](protocol.md) · [Every attempted candidate and seed opened](decisions.json)

| Program, three attempts at each of four caps | Exhaustive seed routes | Staged, fixed requests | Staged, adaptive requests |
|---|---:|---:|---:|
| aha-mont64 | 120 | 68 | 68 |
| crc32 | 120 | 40 | 40 |
| edn | 120 | 47 | 57 |
| huffbench | 120 | 96 | 96 |
| matmult-int | 0 | 0 | 0 |
| nettle-aes | 120 | 40 | 40 |
| nettle-sha256 | 120 | 112 | 112 |
| wikisort | 120 | 73 | 81 |

The evaluator uses verified stock and modified program simulation. Under the repository's clamped clock rule, the ratio of cycle counts is an upper limit on achievable speedup. At three attempts, simulation eliminated 310 of the original 840 seed requests. The measured integrated-area check rejected zero additional original requests. For candidates still in contention, after six or more seeds the mean of the fifth and sixth smallest **observed** frequencies is the highest possible final ten-seed median. Faster results on every remaining seed cannot raise that bound. This check eliminated another 54 seed requests. The program charges all started seeds, including those consumed by a partial route. It never credits performance from an unfinished route. The one-attempt comparison went from 280 to 271 seeds at the same 28 attempts and scores.

The implementation compares against the lower rounding limit of a verified incumbent. It also incorporates a 0.005 MHz upper rounding allowance for the archive's two-decimal per-seed receipts. The live evaluator reads full-precision nextpnr reports. It evaluates only this program, cap and request. A core intended for multiple programs or caps requires a separate bound for every open objective before cancelling work on the shared core. A stopped core has no full training label. Retain the observed cycles, area and prefix when assessing downstream training coverage.

**Combining the iterations.** The estimated-headroom policy backfilled a different set of candidates. Applying the exact stages to its history reproduced the measured incumbent after every request. Under three attempts, its 67 simulations led to 64 mappings, 55 started route batches and 494 seed routes. Nine mapped candidates exceeded the cap. Against the staged fixed requests this traded 18 more seed runs and 11 more mappings for EDN's improvement at +100. The comparable fixed-order experiment with one attempt was identical. [Adaptive policy and attempts](../headroom/replay.json)

**PACE replication.** The original three qrduino requests share one sequence across the primary policies. On the identical local configuration, the first build reached 1.0239×. The union of three recorded simulations calls for one mapping and ten seed routes. The second and third simulations cannot beat 1.0239× even at the stock clock. Exhaustive evaluation used three mappings and 30 routes. This is a counterfactual using existing native records. Parallel worker overlap, simulator compilation, mapping time and routing costs prevent interpreting these counts as measured elapsed-time savings. Every result uses the provisional PicoRV32 ENABLE_MUL=1, ENABLE_DIV=1, FAST_MUL=0 configuration. [PACE hardware receipts](../../pace-cycle-selection/native/pilot.json)

## Using the evaluator

Run the replay from the repository root. It reads the original committed endpoints and raw qrduino reports.

```bash
python scripts/replay_staged_routing.py --adaptive-source results/selection-iterations/headroom/replay.json --output /tmp/staged.json
cmp results/selection-iterations/routing/decisions.json /tmp/staged.json
python -m pytest -q tests/test_staged_routing.py
```

For a new candidate, start with a prepared singleton manifest in a dedicated engine workspace and the matching stock CSV. Use the same PicoRV32 configuration, compiler, program image, constraint and toolchain as the incumbent. The default incumbent is stock. To resume from a winning candidate, pass its verified engine results file. The inspect-only command prints the next make target or the stopping reason.

```bash
python hw/engine/route_gate.py --program "$program" --cap 250 --build-dir "generated/hw/engine/$core" \
  --baseline "$stock_csv" --incumbent "$prior_results"
```

Append `--run-request "$candidate_request" --timeout-seconds 1800` to execute the staged sequence through the engine’s existing make targets. Set the usual tool environment, including the RISC-V prefix. The runner sends make output to stderr and its final decision receipt to stdout. Save both streams and charge the attempt before launch. The terminal `completed` status requires the engine's full semantic, area and timing verification. A native failure returns a nonzero exit status and identifies the target. The runner uses one worker. First-time preparation of the stock baseline, finder inputs and manifest follows the [original native protocol](../../pace-cycle-selection/README.md).

On PACE, I exercised the native driver on the original second qrduino candidate, with the first as its completed incumbent. It regenerated and ran the modified core simulator. The stock and fused program runs exactly reproduced the earlier counters and verified outputs: 13,726,360 and 13,659,620 cycles. Even at the stock clock the second candidate could reach only 1.004886×, below the first result of 1.0239×. The gate stopped in 18.98 s elapsed (18.21 s worker CPU) with zero synthesis or routing calls. A separate manifest step took 0.32 s, and the marked-image check took 0.18 s. The marked and stock binary hashes match the previous pilot. The archive omitted the fused binary hash, so the parity check for that image uses all 56 rewrite sites and exact program counters. A later read-only invocation confirms the final receipt schema. [Native stop receipt](native-stop.json) · [Native reproduction](reproduce-native-stop.sh)

Completed and stopped native receipts can also be appended verbatim to the adaptive ranker's chronological JSON history. It checks program, cap, candidate ID, incumbent and the supplied stopping bound before advancing. An incomplete candidate remains pending.

This single native stop verifies the control flow. The 18.98 seconds do not establish the elapsed time of an alternative ten-seed run on this allocation. A prospective throughput test should time matched staged and exhaustive runs on the same allocation and report shared preparation, simulator, mapping and router time separately.
