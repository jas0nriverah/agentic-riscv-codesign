# Frozen acquisition policy on the QR pilot

All three rules request `85c5c0cc1dbc` first under QR’s original +250 LUT4 cap and three-build allowance. Its archived pilot result is **1.0239×** at +73 integrated LUT4. The empirical rule then stops. The fixed point and optimistic-bound rules request different unmeasured second builds, so their terminal outcomes remain unknown. [Replay and selected measurements](qr-transfer.json)

| Rule | Paid, observed first result | Second decision | Terminal evidence |
|---|---:|---|---|
| Frozen area point and cycle ordering | 1.0239× | Requests `26a04793ff05`, a shift-and-add | Censored |
| Same ordering with optimistic cycle bound | 1.0239× | Requests `b90d4b4fea0d`, a multiply-add-and-shift | Censored |
| Joint empirical gain | 1.0239× | Stops because all remaining mean improvements are zero | 1.0239× at one observed attempt |

The comparison held the ten historical positive-placement requests fixed. All ten have exact release descriptors. The point policies use the historical +45.5 LUT4 integration offset. The empirical rule uses 54 distinct archived calibration cores with a paired area residual and clock ratio for each. It excludes all 124 QR formulas and corresponding physical identities, including entries outside the ten-request pool. The replay uses QR’s matched 13,726,360 stock cycles and 62.91593 MHz clock. Each training sample contributes its clock ratio relative to its own matched stock clock. [Frozen protocol](protocol.md) · [QR stock receipt](../../pace-cycle-selection/native/stock.json)

The first core measured 13,191,525 cycles and routed at 61.91202 MHz. The fixed point uses the protocol’s original instruction-cost estimate, including 927,255 projected cycles saved for this core. The separate prior stock operand profile explains the measured saving of 534,835 cycles. It did not enter this policy replay. Six of ten request formulas match the frozen forest’s fitting data. The first core has no exact fitting formula or feature-vector match. QR was outside the original eight-program hardware replay, and its pilot results were already available for this retrospective comparison. [Original pilot](../../pace-cycle-selection/native/pilot.json) · [Stock shift profile](../stock-shifts/README.md)

The replay revealed only one of the three measured pilot receipts because no policy reached either of the other two before stopping or censoring. It makes no full-pool oracle or terminal comparison against the censored rules. The empirical stop therefore establishes an observed endpoint, with unresolved outcomes for both competing second requests. The replay used zero fits, native descriptor extractions, or hardware builds and reproduced byte for byte. [Reproduction script](../../../scripts/pace-research/build_acquisition_qr.py)

```sh
PYTHONPATH=. taskset -c "$cpu" "$model_py" scripts/pace-research/build_acquisition_qr.py \
  | cmp - results/cpu-node-pace/build-acquisition/qr-transfer.json
```
