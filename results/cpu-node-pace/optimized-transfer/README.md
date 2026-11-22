# Choosing an instruction after optimizing the software

At +750 integrated LUT4 and one request per policy, cycle-first selection chose a constant multiplier for optimized CRC32. It ran in **9,759,302 cycles**, compared with **14,633,542** for placement-aware frequency and **15,852,102** for the optimized stock CPU. Using the original hardware campaign's clock convention gives **1.5945×** for cycle-first and **1.0833×** for frequency. The multiplier executes the same number of instructions as stock. The compiler can prove a register operand is constant across the hot loop and substitute a five-cycle custom operation for each of 174,080 sequential multiplies. [Replay decisions](decisions.json) · [Simulator controls and physical receipts](crc32.md)

| Program and comparison | Integrated allowance | Selected core, LUT4 delta | Verified cycles | Speedup over optimized software with archived clocks |
|---|---:|---|---:|---:|
| CRC32, stock | +750 | Stock, +0 | 15,852,102 | 1.0000× |
| CRC32, frequency | +750 | Address calculation, +76 | 14,633,542 | 1.0833× |
| CRC32, cycle-first with ordinary fusions | +750 | Same address calculation, +76 | 14,633,542 | 1.0833× |
| CRC32, cycle-first including invariant operands | +750 | Constant multiplier, +624 | **9,759,302** | **1.5945×** |
| AHA-Mont64, stock | +100 | Stock, +0 | 24,331,915 | 1.0000× |
| AHA-Mont64, ordinary placement on optimized firmware | +100 | Shift and add, +49 | 18,646,795 | 1.2514× |
| AHA-Mont64, capture operands before overwrite | +100 | Same shift and add, +49 | **17,022,475** | **1.3708×** |

On CRC32 the new finder added one physical formula to nine eligible ordinary fusions. The production base forest predicts 574 isolated LUT4 for the multiplier. The held-out integration offset brings that to +620. At +100, +250 and +500, the point screen defers the multiplier and all three policies select the address calculation. At +750 both fit. The 0.5112× improvement in first-request score requires both discovering the replacement and valuing its cycles. The stock trace predicts the actual savings exactly on both candidates. The cycle-only gain of the multiplier was 1.6243×; its lower clock cost about 0.030×. Its formula occurs in the area forest's original fitting data. Repeating the decision on this development program tests deployment and measured performance. Independent evidence on unseen program families remains open. [Inference receipt](invariant-base.json) · [Original feature and training provenance](../software/crc32-cycle-first.json)

On AHA, allowing the compiler to capture inputs before a register overwrite saved another **1,624,320 cycles** on the same +49 LUT4 core. Both placements used the same core clock, so early capture improved elapsed program performance by **1.0954×** over ordinary placement. The earlier model predicted both AHA cycle counts exactly. [Replayed firmware and checks](aha-mont64.md)

The new cycles come from Verilator runs on the free PACE CPU node. Integrated areas and ten-seed clocks come from the original hardware builds on PicoRV32 with ENABLE_MUL=1, ENABLE_DIV=1, ENABLE_FAST_MUL=0 and iterative shifts. The archive stores clocks rounded to 0.01 MHz. Recomputing CRC's multiplier result from the ten published stock seed values gives 1.5943×; the table uses the repository's published 61.48 MHz stock scalar. New FPGA builds, maps and routes were zero. The separate fresh-routing protocol for CRC32 still requires a matched physical campaign. Both workloads had informed development. The measured outcomes cover the named requests. [Frozen transfer conditions](protocol.json) · [CRC clock provenance](crc32.json) · [AHA clock provenance](aha-mont64.json)

## Where another build would help

Given three slots at +750, cycle-first stopped after its first verified CRC32 result. Each of the other nine candidates had a modeled stock-clock ceiling at or below 1.0833×. Frequency requested a second candidate, `slli(andi(xor(in0,in1),255),2)`. Its optimized-firmware outcome is unknown. The comparison establishes a difference in requests after the first result. The primary experiment measured one request per policy. [Chronological three-slot replay](decisions.json)

The same finder certified zero new replacements on the eight **original** archived firmware images. Five images passed the whole-program control-flow check. Three contained computed transfers outside its supported subset. AES and SHA had zero scalar multiplies in the timed window. WikiSort had 29 executed multiply sites and 29,200 executions, with zero eligible local loop shapes even when the diagnostic ignored unverified incoming transfers. Extending support for these jumps alone would add zero sites on these three binaries. Original CRC32 executed the same number of multiplies as optimized CRC32. Its original firmware provided an ordinary fusion; recompilation moved the constant definition outside the loop. [Program-level coverage and proof limitations](original-controls.json) · [Original CRC32 physical build](../../../hw/engine/results/builds/8157fa297620.json)

The next physical experiment with evidence across programs is the previously frozen signed-16 multiplier at +250. Its standalone implementation measured 136 LUT4. EDN and matmult-int have verified operand widths and functional replacements. A single integrated mapping would establish whether the shared core fits. If it does, evaluate both optimized images on that core and reuse the same ten routed clocks. [Frozen physical design and preflight](../narrow-multiply/README.md) · [EDN evidence](../software/edn-fir-serial-spike.md) · [Matmult-int evidence](../software/matmult-two-column.md)

## How the CPU node contributed

Two pinned workers achieved **1.895×** the simulation throughput of a single worker on the same PACE allocation. Both schedules ran identical firmware and simulators and reproduced every verifier and counter. Eight runs took 51.24 seconds serially and 27.04 seconds in parallel, with about 51 worker CPU seconds in either case. The experiment used the existing free CPU allocation with zero additional queue wait. [Matched timing protocol and per-run results](throughput.md) · [Environment and tests](run.json)

## Reproduce the deployment decision

The small compressed files are the actual hardware-startup stock ELF and ordered stock program-counter trace. Their uncompressed SHA-256 identities match the earlier verified firmware and placement receipts. The ordinary CSV includes the same stock flat and timed trace hashes. The new finder derives the function, constant, registers, and multiply address from stock code. It counts executions only after proving the replacement. At most one firmware is chosen for each physical formula. When both implementations exist, cycle-first chooses the higher modeled gain; the frequency comparator retains the ordinary fusion's retirement savings. [Verified stock identity](../software/crc32-sim-symbols.json) · [Stock placement and ordered trace identity](../software/crc32-joint-placement.json) · [Proof with original register definitions](crc32-sites.json)

From the repository root on a CPU worker with Python 3.11 or later:

```bash
set -euo pipefail
s=results/cpu-node-pace/optimized-transfer
r=scripts/pace-research
w=$(mktemp -d)
xz -dc "$s/crc32-joint.elf.xz" > "$w/stock.elf"
xz -dc "$s/crc32-joint.pcs.u32.xz" > "$w/stock.pcs"
python -m hw.engine.find_invariant_multiply --program crc32 --elf "$w/stock.elf" \
    --timed-pcs "$w/stock.pcs" --output "$w/sites.json"
cmp "$w/sites.json" "$s/crc32-sites.json"
python "$r/optimized_transfer_policy.py" --placement "$w/placement.csv"
cmp "$w/placement.csv" "$s/crc32-placement.csv"
python scripts/replay_selection_headroom.py rank-next --program crc32 --placement "$w/placement.csv" \
    --invariant-mul-sites "$w/sites.json" --base217-budget-screen "$s/invariant-base.json" \
    --stock-cycles 15852102 --cap 750 --builds 1 --output "$w/pick.json"
formula=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["next_request"]["formula"])' "$w/pick.json")
python -m hw.engine.find_invariant_multiply --program crc32 --elf "$w/stock.elf" \
    --timed-pcs "$w/stock.pcs" --output "$w/patch-sites.json" --patch-formula "$formula" \
    --patched-elf "$w/custom.elf" --patched-flat "$w/custom.bin"
python "$r/optimized_transfer_policy.py" | cmp - "$s/decisions.json"
```

The selected firmware hash is in the live request. The patched flat is byte-identical to the measured multiplier firmware. To resume a selection, use the normal chronological attempts file. In the invariant mode the outcome must carry the matching stock flat and timed trace identities. A paid scalar replacement must also identify its patched candidate firmware. For fully measured live runs, pass the matched stock baseline and the full staged receipt. [Live selector](../../../scripts/replay_selection_headroom.py)

To regenerate the ten-candidate inference batch, use the project's pinned model Python and feature cache. Omit `--invariant-mul-sites` to reproduce the nine ordinary requests and compare against `ordinary-base.json`. Both runs use the same frozen estimator.

```bash
python scripts/replay_cycle_selection.py mixed-request --program crc32 --placement "$w/placement.csv" \
    --invariant-mul-sites "$w/sites.json" --output "$w/requests.json"
PYTHONPATH=. "$model_py" "$r/exact_cache.py" --candidates "$w/requests.json" > "$w/features.json"
PYTHONPATH=. "$model_py" scripts/predict.py --model base --candidates "$w/requests.json" \
    --features "$w/features.json" --output "$w/base.json"
cmp "$w/base.json" "$s/invariant-base.json"
```

The eight original controls use the stock ELF, flat image and ordered PCs retained by the earlier transfer replay. After reproducing that workspace, run the following on one CPU. [Eight-program workspace preparation](../early-capture/README.md)

```bash
python "$r/optimized_transfer_policy.py" --archive-controls "$early_workspace" | cmp - "$s/original-controls.json"
```
