# A shared triangular-index table for QRduino

The table reduced QRduino’s measured stock PicoRV32 window from **13,726,360 to 13,140,545 cycles**. It saves 585,815 cycles for a **1.04458×** speedup, compared with the original pilot hardware’s measured **1.0239×** elapsed-time score. The shared table occupies 512 bytes. The final flat image grows by **384 bytes**, from 14,024 to 14,408 bytes, while executable text shrinks by 100 bytes. Timed retirements increase by 4,810. [Measurements and firmware identities](qr-triangular-table.json)

Both shortlisted QRduino multiply candidates cover the triangular index calculation used by the frame mask. The reader `ismasked` and writer `setmask` each take unsigned 8-bit coordinates. They swap the coordinates when needed and then index the mask with `y × (y + 1) / 2 + x`. The experiment replaces the triangular term in both functions with one read-only table of 256 unsigned 16-bit entries. It preserves the coordinate comparison, swap, and mask access. The maximum table value is 32,640, so one 512-byte table covers every possible coordinate without a guard. [Source transformation and replay](../../../scripts/pace-research/qr_triangular_table.py)

The stock and edited runs use the same retained stock PicoRV32 observer and pinned Spike. The rebuilt stock Pico flat image, Spike flat image, raw Spike commit trace, and benchmark counters match the historical QR receipts. Both binaries pass the original benchmark verifier. The independent Spike audit reconstructs the complete `qrframe`, `strinbuf`, `framebase`, and `framask` buffers from committed writes at entry to `freeframe`. All four buffers match for the warmup and each of the five timed encodings. The audit verifies the linked table’s 256 entries and the result of all 17,310 timed lookups and 3,462 warmup lookups. [Measurement and frame hashes](qr-triangular-table.json) · [Stock firmware and trace pins](../stock-shifts/qrduino-source.json)

The two unmeasured singleton requests had original-software cycle ceilings of 1.04465× and 1.04792× at stock frequency. The table is 920 cycles short of the smaller modeled saving and 41,855 short of the larger. Both ceilings apply to the original firmware. The table timing measures stock PicoRV32 and the original pilot score measures different firmware on its routed core. Fused timing on the edited program remains unmeasured. The paired verification took 47.14 seconds on one allocated CPU and used no candidate simulations, maps, or routes. [QR pilot replay and original cycle ceilings](qr-transfer.json)

A subsequent frozen reconstruction recovered the same core's software simulator and measured the combined implementation at 1.02580× over the stock table program. [Measured follow-up](qr-simulator-replay.md)

## Reproduce

Use the pinned Embench and xPack cross tools, retained stock observer, and pinned Spike with its device-tree compiler and runtime dependencies on the allocated CPU.

```sh
work=$(mktemp -d)
PYTHONPATH=. PATH="$dtc_bin:$PATH" taskset -c "$cpu" python scripts/pace-research/qr_triangular_table.py \
  --work "$work" --cross "$cross_bin" --embench "$embench" \
  --observer "$stock_observer" --spike "$spike" \
  | cmp - results/cpu-node-pace/build-acquisition/qr-triangular-table.json
```
