# Can uncertainty estimates save FPGA builds?

A frozen build-selection rule using joint area errors and routed clocks found the best measured feasible singleton in **32 of 32** three-request program–cap trials. It spent **53 requests**, compared with 84 for the fixed cycle-first policy. A simpler rule that defers candidates whose frozen area point exceeds the cap and stops when remaining cycle savings cannot beat the paid incumbent made the same number of requests and found the same scores. We added that simpler rule as an opt-in policy in `rank-next`.

## Retrospective measured shortlist

The original eight programs contribute 70 memberships and 60 distinct physical singleton cores. The table sums requests across the four separate +100, +250, +500 and +750 LUT4 trials, each allowing up to three requests. A program used stock at 1.0 whenever it found no verified improvement. The rightmost column gives the same measured result for all three primary policies.

| Program | Fixed point ordering | Point order with cycle bound | Expected improvement | Best verified timing-adjusted speedup |
|---|---:|---:|---:|---|
| AHA-Mont64 | 12 | 8 | 8 | 1.1198× |
| CRC32 | 12 | 10 | 4 | 1.0661× through +500, 1.4388× at +750 |
| EDN | 12 | 4 | 4 | 1.0060× |
| Huffbench | 12 | 12 | 12 | 1.0037× |
| Matmult-int | 0 | 0 | 0 | 1.0000× |
| Nettle-AES | 12 | 4 | 4 | 1.1063× |
| Nettle-SHA256 | 12 | 12 | 12 | 1.0285× |
| WikiSort | 12 | 12 | 9 | 1.0023× |

The [rule frozen before replay](protocol.md) uses a joint sample per physical calibration core. For each unopened candidate, a sample projects both integrated area and timing-adjusted gain. Only feasible improvements above the current paid incumbent contribute to the mean. It requests the largest positive mean. The seven programs with measured candidates had 42–49 distinct calibration cores each, after excluding the entire evaluation program's inventory, including every shared formula and physical identity. The 69 available isolated forecasts come from exact frozen descriptors. The missing forecast uses the calibration cores' observed areas. Of the 69 supported memberships, 53 overlap the isolated estimator’s original fitting formulas. The uncertainty estimates come from pre-existing, selected hardware records. Collecting equivalent evidence for a new CPU would have an acquisition cost. [Public input points](points.json) · [Calibration folds, attempts, outcomes and oracle gaps](decisions.json)

With one request, all methods used 28 builds across 32 scenarios and reached the oracle 28 times, including four empty pools. With three opportunities, the fixed policy spent 20 requests on feasible slower cores. The expected-improvement policy spent 13. Compared with the bounded point order, the expected-improvement policy removed nine over-budget attempts, six on CRC32 and three on WikiSort. The eight programs and four reused caps are descriptive cases.

## What CPU work is actually saved?

| Three-request policy | Program simulations | Integrated maps | Individual seed routes |
|---|---:|---:|---:|
| Fixed point order | 84 | 53 | 477 |
| Point order with optimistic cycle bound | 62 | 62 | 477 |
| Frozen expected improvement | 53 | 53 | 477 |
| Strict point cap plus cycle bound, post-replay diagnostic | 53 | 53 | 477 |

For the original placement-aware frequency comparator, the same staged workflow used 84 simulations, 63 mappings and 517 seed routes. It reached the feasible oracle in 29 of 32 three-request trials. The base217 point order already reduced that to 53 mappings and 477 routes and reached all 32 oracles. Relative to frequency, that accounts for 10 mappings and 40 routes. [Frequency attempts and feasibility](../../pace-hardware-selection/README.md) · [Matching stage-cost replay](../route-order-and-reuse.md)

The staged evaluator already stopped 31 of the fixed order’s requests after simulation. Avoiding those requests saves 31 simulations and **zero additional mappings or routes** versus that workflow. The optimistic cycle bound alone promoted nine later candidates into paid slots, which required nine additional maps before failing area. All counts use separate cold campaigns for each program and cap. They describe a replay; there is no wall-time estimate from another machine. Even an oracle that scheduled the winner and the slowest seeds first could save at most 47 of the remaining 477 routes under this gate. Every reported winning clock still requires ten seeds. [Per-program staged costs](stage-costs.json) · [Route lower bound](route-bound.md)

If one engineering team evaluates all four caps on the same physical configuration, the 477 route requests correspond to **107 distinct core–seed pairs**. Under this accounting both the strict and fixed policies require 12 distinct mappings. The strict policy requires 15 distinct program/core simulations versus 23 for fixed. A cache supplies a result only when the individual trial asks for it. Each trial spends its original allowance and sees the same outcomes. These counts describe reuse inside the archived campaign; durable reuse across machines requires matching hardware and tool hashes. [Physical operation ledger and cache scopes](physical-reuse.md)

## Where the more complex model loses

We checked all integer LUT caps from +100 to +750 after the primary replay, partitioning the interval at forecast, calibration, and measured feasibility changes. Across 116 program-specific intervals, the only difference in verified scores occurred on CRC32 with one request from **+592 through +619**. The empirical rule favored the constant multiply. At +592, four of its 48 calibration samples suggested it would fit. Its actual cost is +624, leaving stock at 1.0000×. The strict rule kept the multiply behind the budget boundary and selected the +51 LUT4 instruction with a verified 1.0661×. The multiply’s isolated forecast was 574 and its integrated point 620. At +620 through +623 all rules admitted the multiply too soon. The extra budgets reuse the same labels and no policy was retuned. [Exact differing intervals](cap-edges.json)

On the separate qrduino pilot at +250, all three primary rules selected the measured +73-LUT4 core first, scoring 1.0239×. Expected improvement stopped there. Each point policy requested a different unmeasured second core, so its terminal score is unknown. Only three of the ten shortlist cores have measurements. The empirical stop shows a concrete reduction in requested work and leaves open whether it missed a faster feasible core. [Transfer, exclusions and censored decisions](qr-transfer.md)

A paired stock-software experiment then replaced the triangular arithmetic shared by QR’s two multiply candidates with a 512-byte read-only table. Measured stock cycles fell from 13,726,360 to 13,140,545, **1.04458×** against the original stock program. The flat firmware grew by 384 bytes. All six complete QR outputs and all 20,772 lookup results matched. The original +73 LUT4 instruction also passed Spike on this firmware with 132,470 timed uses. Reconstructing its simulator reproduced the original pilot counters, then measured **12,605,690** candidate cycles versus **13,140,545** on stock table firmware. With the original ten-seed median clocks this gives **1.02580× over the faster stock software** and **1.07153× over original stock**. The stock operand profile predicted the 534,855-cycle saving exactly before the measurement. [Paired CPU measurement](qr-triangular-table.md) · [Frozen reconstruction and measured result](qr-simulator-replay.md)

## Use the simpler rule

The opt-in `--base217-budget-screen` consumes a normal `scripts/predict.py --model base` receipt, applies the program-held-out integration offset, leaves unsupported estimates eligible and reports which candidates it deferred. It ranks the remaining singletons by estimated cycles saved, then retirements saved, then canonical formula. After each paid result it applies the existing optimistic cycle bound. The command below gives CRC32’s first request at +500. Supply `--attempts` with chronological receipts to resume. A matched stock CSV binds new verified results to their own baseline cycles and clock. The other selection policies retain their existing inputs and ordering. [Live selector](../../../scripts/replay_selection_headroom.py) · [Production inference receipt](base-predictions.json)

```bash
study=results/cpu-node-pace/build-acquisition
python scripts/replay_selection_headroom.py rank-next \
  --placement hw/engine/results/placeability.csv --program crc32 \
  --base217-budget-screen "$study/base-predictions.json" \
  --stock-baseline hw/results/baseline.csv --cap 500 --builds 3
```

The live command reproduced all 64 terminal decisions of the strict cutoff diagnostic, including 81 requested builds, eight empty trials, each ordered core identity and every verified endpoint. This check used verified historical scores through the original archived-score input because only rounded seed MHz survived for those comparisons. The CLI also accepts current full-precision staged receipts. Treat the point cap as an optional acquisition heuristic. Its suitability outside these workloads remains open. [Live parity check](live-check.json)

## Reproduce on the free PACE CPU

Use one allowed CPU and the pinned inference environment for the optional export. The calculations below the export run with the committed points and ordinary Python. No hardware builds, descriptor extraction, model fits or synthetic labels are needed. Use the per-study commands for QR and the software follow-ups. [Inference environment](../portable-inference/README.md) · [CPU accounting and tests](run.json)

```bash
set -euo pipefail
study=results/cpu-node-pace/build-acquisition
r=scripts/pace-research
PYTHONPATH=. taskset -c "$cpu" "$model_py" "$r/build_acquisition.py" --export-points | cmp - "$study/points.json"
taskset -c "$cpu" "$py" "$r/build_acquisition.py" --replay "$study/points.json" | cmp - "$study/decisions.json"
taskset -c "$cpu" "$py" "$r/acquisition_stage_costs.py" "$study/decisions.json" | cmp - "$study/stage-costs.json"
taskset -c "$cpu" "$py" "$r/acquisition_cap_edges.py" "$study/decisions.json" | cmp - "$study/cap-edges.json"
taskset -c "$cpu" "$py" "$r/acquisition_route_bound.py" | cmp - "$study/route-bound.json"
taskset -c "$cpu" "$py" "$r/acquisition_live_check.py" "$study/base-predictions.json" | cmp - "$study/live-check.json"
```

To regenerate the selector's standard inference receipt, preserve the candidate serialization used by the production receipt. Use the pinned inference Python and an empty scratch directory.

```bash
tmp=$(mktemp -d)
python - "$study/points.json" "$tmp/requests.json" <<'PYTHON'
import json, sys
from pathlib import Path
rows = json.loads(Path(sys.argv[1]).read_bytes())["requests"]
supported = [{k: v for k, v in row.items() if k != "isolated_lut4"}
             for row in rows if row["isolated_lut4"] is not None]
Path(sys.argv[2]).write_text(json.dumps(supported))
PYTHON
PYTHONPATH=. taskset -c "$cpu" "$model_py" "$r/exact_cache.py" --candidates "$tmp/requests.json" > "$tmp/features.json"
PYTHONPATH=. taskset -c "$cpu" "$model_py" scripts/predict.py --model base \
    --candidates "$tmp/requests.json" --features "$tmp/features.json" --output "$tmp/base.json"
cmp "$tmp/base.json" "$study/base-predictions.json"
```
