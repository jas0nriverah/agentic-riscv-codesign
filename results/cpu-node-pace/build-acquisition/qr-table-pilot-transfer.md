# The QR pilot instruction on triangular-table firmware

The original +73 LUT4 QR core’s instruction, `andi(sra(in0,in1),1)`, remains functionally compatible with the table firmware. The archived manifest and ordinary rewriter place the same custom opcode at 18 executed sites. Spike verified all **132,470 timed replacements**, the ordered original operands and results, and the retirement reduction from 2,779,591 to 2,647,121. Both images match all six complete QR frame snapshots and their associated buffers. All 17,310 timed and 3,462 warmup table lookups also match. [Placement and functional receipt](qr-table-pilot-transfer.json) · [Table firmware measurements](qr-triangular-table.md)

The exact historical candidate simulator could not be recovered from the available workspace or scratch. The archived job-local path is absent, and the pilot evidence bundle contains the core manifest, results and route reports but no executable. The replay used Spike’s standalone functional model of the archived instruction. Combined candidate cycle and timing-adjusted measurements remain unavailable. [Original pilot receipt](../../pace-cycle-selection/native/85c5c0cc1dbc.json)

The timed shift amounts span 0 through 7. Applying the repository’s shift cost model and the original core’s archived five-cycle custom service yields **534,855 projected cycles saved**, compared with the original pilot’s measured 534,835-cycle saving on its earlier firmware. Subtracting the projection from the verified table firmware’s 13,140,545 cycles gives **12,605,690 projected cycles**. With the archived ratio of 61.91202 MHz to 62.91593 MHz, that would be **1.02580× over stock table software**. These are profile-based estimates. No candidate simulations, hardware compilations, maps, or routes ran. [Source and reproduction](../../../scripts/pace-research/qr_table_pilot_transfer.py) · [Original shift profile](../stock-shifts/README.md)

A subsequent frozen reconstruction recovered the same core's software simulator and measured the combined implementation at 1.02580× over the stock table program. [Measured follow-up](qr-simulator-replay.md)

## Reproduce

Use the `table` scratch subdirectory created by the [table replay](qr-triangular-table.md#reproduce). Set `spike_source` to the source corresponding to the pinned Spike executable, and use the same device-tree compiler and runtime dependencies as the first run.

```sh
work=$(mktemp -d)
PYTHONPATH=. PATH="$dtc_bin:$PATH" taskset -c "$cpu" python scripts/pace-research/qr_table_pilot_transfer.py \
  --table "$table" --work "$work" --cross "$cross_bin" --spike "$spike" \
  --spike-source "$spike_source" --cxx "$cxx" \
  | cmp - results/cpu-node-pace/build-acquisition/qr-table-pilot-transfer.json
```
