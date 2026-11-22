# Selecting a shared signed-16 multiplier from stock firmware

Four-column blocking improved matmult-int from 22,545,062 to **21,012,342 stock cycles**, a **1.07294×** gain over the two-column control for zero extra LUT4 and 128 additional firmware bytes. Both versions produced the same 46 complete timed matrices. Exposing the established operand widths in the four-column private kernel then made its multiplier automatically discoverable at **exactly the same stock cycles, retirements and firmware size**. This second change affects which hardware ISAForge can request. [Stock measurements](../software/matmult-four-column.md) · [Typed software and functional verification](../software/matmult-four-column-typed.md)

| PicoRV32 firmware | Measured stock cycles | Statically certified timed multiplies from ELF alone, weighted using the stock trace | Projected serial cycles | Clock retention needed to beat its own software |
|---|---:|---:|---:|---:|
| EDN with FIR unrolling | 32,912,956 | 546,273 across 19 sites | 22,533,769 | >68.46% |
| Matmult, two columns | 22,545,062 | 0 | 15,553,062 using a separate private-kernel proof | >68.99% |
| Matmult, four columns | 21,012,342 | 0 | 14,020,342 using a separate private-kernel proof | >66.72% |
| Matmult, four columns with signed operands | 21,012,342 | **368,000 across four sites** | 14,020,342 | >66.72% |

All projections assume the sequential PicoRV32 multiplier (`ENABLE_MUL=1`, `ENABLE_DIV=1`, `ENABLE_FAST_MUL=0`), 40 cycles per original multiply and 21 cycles of whole-core service for the serial replacement. They use the existing capped candidate/stock clock ratio. The two-column hardware proposal would require more than **74.02%** of stock clock to beat the faster four-column software. Combining the signed four-column patch with FIR-unrolled EDN changes the joint threshold to **68.46%**, with EDN limiting. Actual candidate cycles, integrated LUT delta and routed clock are missing. The best **verified** outcome relative to each fastest stock control is currently **1.0×**. [Joint area and timing sensitivity](shared-decision.json) · [Stock coverage](stock-width-transfer.json)

## Which first request changes?

On typed matmult, the compiler placement replay found one ordinary formula and zero executed places to fuse it. The signed-16 finder proves both MUL operands from the five signed halfword loads in the inner loop. It needs no kernel-specific list of PCs. The ELF, ordered PCs, custom words and patched image are bound to the request. Spike checked the patched image against **2.1 million architectural commits** and all **368,000 timed products**. The source typing is justified by the private benchmark’s initialized operands in [0, 8094]. The public matrix API still accepts full-width elements. [Ordinary placement CSV](typed-matmult-placement.csv) · [Matched patched firmware](../software/matmult-four-column-typed-serial.json)

| Typed matmult cap | Ordinary cycle-first | Placement-frequency after admitting proved sites | Cycle-first after admitting and pricing the serial core |
|---:|---|---|---|
| +100 LUT4 | Stock | Request serial | Stock |
| +250, +500, +750 LUT4 | Stock | Request serial | Request serial |

The singleton frequency replay spends its slot when there is one eligible candidate, even when the replacement saves zero retirements. Both policies pick the same design at +250. The integrated area screen changes the +100 request. Its matmult-excluded point is **+182** (136 standalone LUT4 plus 46). There are zero ordinary eligible rows requiring a forest prediction on this firmware. The forest’s standalone estimate for the combinational version of the same formula is 758.71 LUT4. Reusing that number for the serial implementation would suppress the +250 experiment. [First requests at all caps](typed-matmult-decisions.json) · [Combinational model receipt](model.json)

Across eight **original** archived programs, only EDN produced certified executed sites. At +250, +500 and +750, its first cycle-first request changed from the archived +93 LUT4 instruction (1.0060× on original EDN) to the serial design. The other 29 of 32 first requests stayed unchanged. Five original images passed whole-program control-flow verification. Three had unsupported indirect transfers, including WikiSort with 29,200 observed low-word multiplies. None of their unproved sites was charged. On the optimized FIR image, the finder generated the exact patch previously checked in Spike. These are development and archive comparisons. [Per-program requests with available physical outcomes](stock-width-decisions.json) · [FIR site proof](fir-stock-width-sites.json)

At +250 the joint screen uses +45 from 49 unique archived combinational implementations after excluding both evaluation programs and their candidate formulas. Adding their individual offsets to 136 would yield an under-cap estimate for 48 of 49 reference cores. The serial unit already includes its interface, and its integration behavior has never been measured. The 48/49 count describes sensitivity to the choice of reserve. One stock and one candidate mapping, with seeds 1–10 for each, could resolve the question for both programs. PACE preflight authenticated the exact images and 11 toolchain files, with zero new candidate builds. [Shared preflight](shared-typed-preflight.json) · [Driver, acceptance and reproduction](matmult-transfer.md)

## Reproduce the deployment result

Run from the repository root. The two small compressed input files contain the typed Pico ELF and packed little-endian stock PCs. The checked-in placement CSV was regenerated by marking assembly sites, relinking with the same flags, and requiring the marked flat image to be byte-identical to stock.

```bash
set -euo pipefail
s=results/cpu-node-pace/narrow-multiply
r=scripts/pace-research
w=$(mktemp -d)
xz -dc "$s/typed-matmult.elf.xz" > "$w/stock.elf"
xz -dc "$s/typed-matmult.pcs.u32.xz" > "$w/stock.pcs"
python -m hw.engine.find_signed16_multiply --program matmult-int --elf "$w/stock.elf" \
    --timed-pcs "$w/stock.pcs" --output "$w/sites.json" \
    --patch-formula 'mul(srai(slli(in0,16),16),srai(slli(in1,16),16))' --patched-flat "$w/serial.bin"
python scripts/replay_selection_headroom.py rank-next --program matmult-int \
    --stock-cycles 21012342 --placement "$s/typed-matmult-placement.csv" --signed16-sites "$w/sites.json" \
    --base217-budget-screen results/cpu-node-pace/build-acquisition/base-predictions.json \
    --cap 250 --builds 1 --output "$w/first.json"
python "$r/matmult_typed_policy.py" rank --placement "$s/typed-matmult-placement.csv" | cmp - "$s/typed-matmult-decisions.json"
python "$r/signed16_portfolio.py" | cmp - "$s/shared-decision.json"
```

The request binds physical implementation `16383da7c922…` to typed candidate firmware `3dd71787fff5…`. The same physical core can serve other firmware with a distinct request ID. The measured result importer checks the implementation, program-specific firmware, stock cycles and timed trace before charging a result. The two-primary-workload test using simulated hardware stages exercises this connection with real firmware. [Importer](../../../scripts/pace-research/shared_serial_rank_attempt.py) · [Tests and PACE timing manifest](selection-run.json)

To regenerate the compiler placement and eight-program decision receipts, first reproduce the stock firmware workspaces from the cited stock software studies. Set `cross` to the xPack bin directory and `typed` to the directory containing the compiled typed ELF, assembly and trace.

```bash
python "$r/matmult_typed_policy.py" prepare --firmware "$typed" --cross "$cross" --embench "$embench" --out "$w/placements"
cmp "$w/placements/placement.csv" "$s/typed-matmult-placement.csv"
python "$r/signed16_stock_transfer.py" --archive "$original_eight" --fir "$fir" --blocked "$two_column" \
    --four "$four_column" --typed "$typed" --out "$w/all-sites" | cmp - "$s/stock-width-transfer.json"
python "$r/signed16_shortlist.py" --sites "$w/all-sites" | cmp - "$s/stock-width-decisions.json"
```

The archive workspace comes from the early-capture replay. The FIR workspace contains the unrolled `double.elf`, `pico.bin` and `pico.pcs`. Every stock flat file and ordered trace is checked against the relevant software receipt. [Original eight programs](../early-capture/README.md) · [FIR software](../software/edn-fir-unroll.md) · [Two-column software](../software/matmult-two-column.md) · [Four-column software](../software/matmult-four-column.md) · [Typed software](../software/matmult-four-column-typed.md)
