# Headroom for follow-up builds

The headroom gate saved **17 of 84 integrated attempts** at a three-build allowance in the matched PicoRV32 archive. It gained **0.0010×** on EDN at +100 LUT4 and tied in the other 31 scenarios. Backfill introduced **nine over-budget attempts** across two distinct cores. The single-build results were identical because the gate acts after a verified feasible build has beaten stock. [Frozen protocol](protocol.md) · [All decisions and attempts](replay.json)

The policy uses the same targeted integrated-area screen and its ordered shortlist as the current policy. For stock cycle count `B` and estimated cycle gain `s`, `s/B` is the break-even clock loss against stock. A static sort on this fraction is exactly the saved-cycle sort already studied. Here the gate compares the optimistic stock-clock speedup `B/(B-s)` with the measured incumbent and skips lower-ceiling candidates. It retains candidates with a data-dependent shift and stops when the shortlist is exhausted. The model's cycle-only estimate provides the ceiling conditional on its cycle assumption. [Earlier cycle-first diagnostic](../../model-evidence-audit/README.md#5-what-a-perfect-model-could-recover-on-the-existing-hardware-shortlist)

## Matched archive

There are eight programs at four caps. The empty `matmult-int` shortlist contributes four stock outcomes at each allowance. Each attempt below is counted for its own program, cap and allowance. Unique IDs deduplicate physical cores within each allowance. [All decisions and attempts](replay.json)

| Allowance | Current → headroom attempts | Unique cores | Over cap | Failed verification | Beat stock | At shortlist oracle | Gains / ties / regressions |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 28 → 28 | 8 → 8 | 0 → 0 | 0 → 0 | 24 → 24 | 28 → 28 | 0 / 32 / 0 |
| 3 | 84 → 67 | 21 → 16 | 0 → 9 | 0 → 0 | 28 → 28 | 31 → 32 | 1 / 31 / 0 |

The three-build gate backfilled 14 requests beyond the original prefixes and left 31 original requests unreached. Seven scenarios saved one attempt and five saved two. Auditing all 146 skips against the recorded shortlist found zero verified feasible candidates that exceeded the incumbent at the time of the skip. An estimated ceiling can still miss an improvement on a new workload. [Per-scenario skip audit](replay.json)

| Integrated cap | Attempts at allowance three | Added over-cap attempts |
|---|---:|---:|
| +100 | 21 → 18 | 3 |
| +250 | 21 → 17 | 3 |
| +500 | 21 → 17 | 3 |
| +750 | 21 → 15 | 0 |

- EDN +100 gained from **1.0050× to 1.0060×** on its third attempt by reaching `add(srai(add(slli(in0,1),in0),15),in1)` at +93 LUT4. The replaced attempt measured 0.9419× at +82 LUT4. The winning instruction was already measured for other caps.
- At +100, +250 and +500, CRC32 backfilled the +624 and +1,458 LUT4 multiplies and WikiSort backfilled the same +624 LUT4 multiply. These nine attempts account for all added cap violations.
- Each policy made two one-build and four three-build probe requests across the archive. All six requests used the same previously recorded successful isolated map with 2.147 seconds elapsed. The gate made zero additional probes. This replay used zero new maps or integrated builds. [Original probe study](../../pace-targeted-area/README.md) · [All decisions and attempts](replay.json)

## Frozen qrduino pilot

At +250 and allowance three, both policies opened `andi(sra(in0,in1),1)` first and observed **1.0239×** at +73 LUT4. The current second and third attempts measured **0.9146×** and **0.9313×**. The headroom gate skipped them using cycle-only estimates of **1.0049×** and **1.0136×**. It also skipped one unmeasured candidate with a lower estimated ceiling. Its new second request, `andi(sra(in0,andi(xori(in1,-1),7)),1)`, has a data-dependent shift and lacks a saved pilot outcome. The observed adaptive prefix therefore covers one request and retains the measured 1.0239× incumbent. The result of the new build, the third request, and the terminal comparison remain unknown. [Frozen requests](../../pace-cycle-selection/native/requests.json) · [Published pilot outcomes](../../pace-cycle-selection/native/pilot.json) · [Shadow replay](replay.json)

## Use on a new program

The `rank-next` command takes the same placement inventory and isolated prediction files as the current selector. It uses existing probe receipts and reports unavailable probes. Supply the same cap, allowance, prediction files, probe cache and matched stock baseline CSV across calls. Use the same CSV for staged routing and selection. Omit `--attempts` for the first request. [Implementation](../../../scripts/replay_selection_headroom.py)

```sh
python scripts/replay_selection_headroom.py rank-next \
  --program new-program --placement placement.csv \
  --original-points original.json --resource-points resource.json \
  --cap 250 --builds 3 --stock-baseline "$stock_csv" \
  --probe-cache probe-receipts/ --attempts attempts.json
```

`attempts.json` is a chronological array. Record `candidate_id`, `verified`, integrated `lut_delta` and timing-adjusted `speedup` for verified builds. For failed builds use `verified: false`. To register a request with a pending outcome, put just its `candidate_id` in the last entry. The command returns `request_build`, `awaiting_outcome`, or `complete` with the total allowance, requests made, outcomes available, and unrequested slots. It checks that the submitted attempts match the policy's prior requests. A pending outcome blocks later requests until its entry is updated.

Append the staged routing command’s full JSON receipt for each attempt. With `--stock-baseline`, the live selector binds each staged receipt to the verified row’s stock cycles and Fmax. A completed result must provide ten full-precision seed clocks and the measured candidate cycle and LUT counts. The selector recomputes the clamped timing-adjusted score and compares the final four-decimal result to the receipt. A cycle, area or clock stop spends one attempt and carries no verified speedup. The selector checks its measured bound against the incumbent and reports it separately from a failed verification. For legacy histories containing already verified scores without stage fields, `--stock-cycles` remains available. That mode does not bind a historical receipt to a specific stock clock. [Staged runner](../routing/README.md)

## Reproduction

`next_build` takes the remaining shortlist in screened order, the matched stock cycle count and the best verified cap-feasible timing-adjusted speedup. It returns the next candidate and the skipped prefix. `run_policy` shows how to update the incumbent after each measurement and preserves the stock fallback. The replay uses frozen predictors, existing mapping receipts and the published ten-seed outcomes. [Implementation](../../../scripts/replay_selection_headroom.py) · [Tests](../../../tests/test_selection_headroom.py)

```sh
python scripts/replay_selection_headroom.py replay --output /tmp/selection-headroom-replay.json
cmp results/selection-iterations/headroom/replay.json /tmp/selection-headroom-replay.json
python -m unittest discover -s tests -p 'test_selection_headroom.py'
```
