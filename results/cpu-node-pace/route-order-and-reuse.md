# Does changing what runs first on a CPU node improve selection?

The archived CRC32 frequency policy had already committed to three candidate requests at +750 integrated LUT4. Simulating all three first and mapping in descending cycle-only speedup put the constant multiply first. After it reached 1.4388×, neither remaining candidate could beat it even at the stock clock. This eliminated one Yosys mapping and ten nextpnr seed routes in replay. The frozen base217 cycle-first selector already chose this multiply on its first request. Frequency chose it **second** in its original three-request sequence. [Batch decisions](batch-route-schedule.json)

| Program | Per-program result |
|---|---|
| CRC32 | The multiply took 15,324,111 vs 22,461,391 stock cycles, +624 integrated LUT4, 60.35 vs 61.48 MHz. The clock reduced its 1.4658× cycle gain to 1.4388×. The other two requests both took 21,242,831 cycles. Their upper bound of 1.0574× justified stopping before mapping. |
| WikiSort | At +750 and one request, the measured clock of the same multiply previously built for CRC32 moved it behind a stack adjustment. The multiply and stack adjustment scored 0.9934× and 0.9857× respectively. Both selectors kept stock. Given three requests, the prior-core policy reached 1.0023× on request two and the cold policy on request three. The prior-core policy's history here includes earlier programs with a three-request allowance. |
| AHA-Mont64, EDN, Huffbench, Nettle-AES, Nettle-SHA256 | Candidate scheduling changed zero mapping or route counts. Reusing prior measurements for ranking changed zero request prefixes. |
| Matmult-int | Empty shortlist at all four caps, zero requests and stock at 1.0×. |

Each candidate was a singleton on PicoRV32 with ENABLE_MUL=1, ENABLE_DIV=1, ENABLE_FAST_MUL=0. Every verified winning clock used all ten seeds. The ascending-seed gate uses conservative bounds for rounded clocks and incumbents. The same integrated cap and charged requests apply to the two schedules. The batch schedule requires an irrevocable fixed prefix and processes the already charged requests in ascending simulated cycles, with ties in original request order. Only the endpoint at the declared allowance is comparable. [Measurement gate](../../hw/engine/route_gate.py) · [Archive and matched CPU baseline](../pace-cycle-selection/README.md)

| Fixed policy | Build allowance | Charged requests across all programs and caps | Original mappings / routes | Cycle-ordered mappings / routes | Original-order routes using slowest stock seeds first |
|---|---:|---:|---:|---:|---:|
| Frequency | 1 | 28 | 28 / 272 | 28 / 272 | 276 |
| Frequency | 3 | 84 | 63 / 517 | 62 / 507 | 511 |
| Base217 cycle-first | 1 | 28 | 28 / 273 | 28 / 273 | 274 |
| Base217 cycle-first | 3 | 84 | 53 / 477 | 53 / 477 | 471 |

Every endpoint matched exhaustive measurement across two policies, eight programs, four caps and two allowances. Different caps, programs and policies reuse physical cores. Counts sum logical stage calls with an independent cold start per decision. Across all 128 decisions, slowest-stock-seed ordering lowered the union of distinct core/seed pairs from 127 to 126 and increased the work in 13 decisions. Its two one-request totals both got worse. Use the existing numeric seed order. [Candidate order and stage counts](batch-route-schedule.json) · [Seed order, denominators and verification](stock-seed-order.json)

## Can earlier programs supply a better model input?

A separate replay compared the frozen base217 cycle-first policy with one that uses measured area and median clock when it has previously bought the exact same hardware. On unseen cores it retains the existing area forecast and assumes stock clock. Each selector owned its own history. Each candidate still cost one attempt and required the target program's own verified result. Cold rankings reproduced all original choices. Previous hardware affected two WikiSort prefixes at +750. Verified endpoints tied in **64/64** cases. Opportunities to reuse hardware are limited. Only nine of the sixty shortlist cores appear in multiple programs. Eight program–cap–allowance cases have no candidates. The frozen forest also saw 53/69 covered memberships as fitting formulas. [Warm-core protocol](warm-core-protocol.md) · [All prior sources, attempts and outcomes](warm-core-selection.json)

At +750, a prior clock correctly identified one losing WikiSort candidate. The policy spent its first attempt on another candidate whose routed clock was still unknown. Across the entire shortlist, the cold cycle-first selector already reached the oracle on 28/32 one-build decisions and 32/32 three-build decisions. The remaining four one-build gaps are the same 0.0023× WikiSort opportunity repeated across caps. The available evidence supports putting the next hardware label into the frozen optimized-firmware CRC32 policy disagreement. Ranking 10,000 additional synthetic circuits would supply neither the new program's verified cycles nor its matched post-route clock. [Existing one-build decisions](base217-shortlist.md) · [Frozen optimized CRC32 experiment](software/crc32-joint-hardware-spec.json)

## CPU-node verification

On the existing free PACE ICE CPU allocation 7241215 (12 allocated Intel Xeon CPUs, 60 GB, no GPU), each script occupied a single pinned CPU. Replaying batch order, seed order and cross-program ranking took 0.94, 0.99 and 0.81 seconds elapsed respectively in one byte-for-byte verification run. User plus system CPU times were 0.82, 0.87 and 0.65 seconds. These single-run figures describe reproduction cost on this host. This iteration ran zero fits and zero FPGA builds, so no native wall-time saving or model-quality gain was measured. Allocation queue time was one second; the running allocation incurred zero additional queue time. [Allocation manifest](allocation.json)

From the repository root, use Python 3.11+ in the project environment. Setting pipefail ensures a failed replay cannot be hidden by the comparison command.

```bash
set -o pipefail
for script in batch_route_schedule stock_seed_order warm_core_selection; do
    python "scripts/pace-research/$script.py" | cmp - "results/cpu-node-pace/${script//_/-}.json" || exit 1
done
python -m pytest -q tests/test_batch_route_schedule.py tests/test_stock_seed_order.py tests/test_warm_core_selection.py
```

The three receipts reproduced byte for byte. The combined regression run on a single allocated CPU passed 190 tests and 16 subtests, covering the new replays, route gating, archive selection, firmware preflight, candidate discovery and model inference.
