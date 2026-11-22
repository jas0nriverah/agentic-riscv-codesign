# What changed when base217 chose the first request

All three changed first requests were checked against the original benchmark and archived physical implementations. The evidence applies to the same first requests in ordinary and early-capture placement. [Per-request evidence](changed-first-requests.json) · [Frozen ranking](base217-rerank.md)

| Program and cap | Archived ridge first | Frozen base217 first | Consequence |
|---|---|---|---|
| CRC32 +500 | `6b4e8e1755a7`, +690 LUT4 | `094e75b73f62`, +51 LUT4 | Ridge spends the request on an over-cap core. Base217 selects the archived **1.0661×** implementation with its original verified placement. The rebound ridge firmware’s **1.4471×** score is inferred from the equivalent multiply core and the ridge core’s routed period. It remains over cap. |
| EDN +100 | `1f22f96b4a51`, +48 LUT4, **1.0050×** | `4cb53bc9f1b4`, +93 LUT4, **1.0060×** | Both archive scores transfer. The reconstructed stock members, placement lines, encoded custom words and timed counts match the original placement convention. |
| WikiSort +500 | `6b4e8e1755a7`, +690 LUT4 | `3d8dcca1cc8b`, +82 LUT4 | Ridge exceeds the cap. Base217 fits, but its model ceiling is **0.94329×** against original stock at its archived clock and **0.90036×** against the faster verified stock software. The bound firmware’s cycles remain unmeasured. |

CRC32 uses the earlier proof of identical rebound multiply firmware and matching PCPI behavior under its zero-operand contract. The base217 choice reproduces its archived direct placement. [CRC32 proof and archived measurements](crc32-binding.json)

For EDN, assembled markers reproduced the original stock binary byte for byte. The ridge winner has three fused sites with 4,350, 4,350 and 13,050 timed executions. The base217 winner has one fused site with 13,050 executions. Neither has a cold fused site. Both cores’ ten-seed routed medians exceed stock’s 61.48 MHz, so the original score uses the 16.2655 ns stock period for both. The archive measured 34,675,402 and 34,640,602 cycles, respectively. These measurements transfer to the matched placements. [EDN archive for ridge](../../../hw/engine/results/builds/1f22f96b4a51.json) · [EDN archive for base217](../../../hw/engine/results/builds/4cb53bc9f1b4.json)

For WikiSort, the stock trace confirms 2,000 constant-multiply executions and 19,793 stack-pair executions for the ridge core. The base217 core covers those same 19,793 stack-pair executions and 399 shift-and-add executions. Two ridge and three base217 fused sites are cold in the timed window. Pricing each logical substitution with the conservative instruction model gives upper savings of 101,793 and 24,581 cycles, respectively. Their best modeled times at stock clock are 6,814,336 and 6,891,548 cycles. Both exceed the 6,601,371 cycles measured for faster stock software even before applying their archived routed clocks of 60.70 and 57.79 MHz. [WikiSort bound and trace joins](changed-first-requests.json) · [Verified faster software](../software/wikisort-divmask.md)

The replay rebuilds marked stock firmware and the two EDN fused images. It runs the same binding proofs and placement code as the full-inventory selector and checks the archived ten-seed physical measurements. It used **2.67 seconds elapsed** on one allocated CPU and performed zero candidate simulations, maps or routes. Use the retained stock assembly and trace directories from the full-inventory replay. [Reproduction script](../../../scripts/pace-research/open_inventory_changed_requests.py)

```sh
work=$(mktemp -d)
env -i LC_ALL=C PYTHONPATH=. PATH="$cross_bin:/usr/bin:/bin" \
  taskset -c "$cpu" "$py" scripts/pace-research/open_inventory_changed_requests.py \
  --retained "$retained" --cross "$cross_bin" --yosys "$cad/bin/yosys" --work "$work" \
  | cmp - results/cpu-node-pace/open-inventory/changed-first-requests.json
```
