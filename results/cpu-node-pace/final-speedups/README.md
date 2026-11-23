# Final PACE program speedups

The latest shared-core study reached a **1.4763× maximum** and **1.4575× arithmetic mean** over optimized software across its two primary workloads under a +250 integrated LUT4 cap, using +154 LUT4. Adding the H.264 stock fallback lowers the mean to **1.3050×** across three distinct programs. Each cohort counts each program family once.

| Cohort | Programs | Maximum | Arithmetic mean | Geometric mean | Median |
|---|---:|---:|---:|---:|---:|
| Shared core, +250 cap, two primaries | 2 | 1.4763× | 1.4575× | 1.4574× | 1.4575× |
| Shared core, +250 cap, including H.264 | 3 | 1.4763× | 1.3050× | 1.2854× | 1.4388× |
| Mixed-cap portfolio, six programs | 6 | 1.5945× | 1.3582× | 1.3450× | 1.4048× |
| Mixed-cap portfolio, including H.264 | 7 | 1.5945× | 1.3070× | 1.2892× | 1.3708× |
| Original archive, +250 cap, up to three requests | 8 | 1.1198× | 1.0416× | 1.0406× | 1.01725× |

The arithmetic mean gives each program ratio equal weight, the geometric mean averages ratios on a log scale, and the median reports the middle of the distribution. The cohort and statistic together define the reported number. The ratios describe target-program performance on PicoRV32. PACE host-side measurements such as the 1.895× increase in simulator throughput use CPU wall time and a separate experiment. [PACE throughput receipt](../optimized-transfer/throughput.md)

## Shared-core comparison under a +250 LUT4 cap

The fastest feasible implementation uses the +154 LUT4 dedicated-carry core on typed four-column matmult and FIR-unrolled EDN. The H.264 decoder runs on stock at +0 LUT4. Each row compares the same firmware optimization level on stock. The original-EDN control remains part of the experiment and shares the EDN family with the unrolled firmware. [Measured policy outcomes](../hard-carry/policy-outcomes.json) · [Matched implementation data](../hard-carry/validation.json)

| Program and stock baseline | Selected core | Stock cycles | Selected cycles | Stock → selected, inferred ms | Speedup |
|---|---|---:|---:|---:|---:|
| Matmult-int, typed four-column | Dedicated carry | 21,012,342 | 14,020,342 | 333.9749 → 226.2252 | 1.476294× |
| EDN, FIR-unrolled | Dedicated carry | 32,912,956 | 22,533,769 | 523.1259 → 363.5936 | 1.438765× |
| H.264, complete invocation | Stock | 203,300 | 203,300 | 3.2313 → 3.2313 | 1.000000× |

Infer milliseconds as `cycles / (1,000 × median routed MHz)`. Stock routed at a median 62.9159317 MHz and dedicated carry at 61.9751511 MHz, using ten seeds each. The speedup score multiplies the cycle ratio by the candidate-to-stock clock ratio capped at 1.0. H.264's dedicated-carry run had 200,792 cycles and an inferred 3.2399 ms, giving 0.997351× and leaving stock fastest. The H.264 result is a post-holdout development diagnostic. [Frozen clock rule](../hard-carry/protocol.json) · [H.264 replay](../hard-carry/h264-replay.json)

## Mixed-cap portfolio

This descriptive portfolio takes the strongest reported feasible outcome for each named family against its optimized stock software where available, or its matched stock control for SHA-256 and H.264. The first six rows define the six-program cohort. Adding H.264 gives the seven-program cohort. The studies used different area caps and candidate acquisition protocols. CRC32, AHA-Mont64 and QRduino reuse measured area and clocks from archived builds with new simulator cycles. The carry comparison and SHA-256 use matched integrated measurements. [Optimized CRC32 and AHA-Mont64](../optimized-transfer/README.md) · [SHA-256 measurement](../measurement/README.md) · [QRduino replay](../build-acquisition/qr-simulator-replay.md)

| Program and stock baseline | Cap / selected delta (LUT4) | Stock → selected, inferred ms | Speedup |
|---|---:|---:|---:|
| CRC32, optimized | +750 / +624 | 257.8416 → 161.7117 | 1.594452× |
| Matmult-int, typed four-column | +250 / +154 | 333.9749 → 226.2252 | 1.476294× |
| EDN, FIR-unrolled | +250 / +154 | 523.1259 → 363.5936 | 1.438765× |
| AHA-Mont64, optimized | +100 / +49 | 395.7696 → 288.7123 | 1.370810× |
| Nettle-SHA256, matched benchmark stock | +250 / +79 | 322.2806 → 259.2846 | 1.242961× |
| QRduino, optimized table | +250 / +73 | 208.8588 → 203.6065 | 1.025796× |
| H.264, complete invocation | +250 / +0 | 3.2313 → 3.2313 | 1.000000× |

**Maximum against original software.** CRC32's optimized firmware with the +624 LUT4 constant multiplier reached **2.2591× over original stock**, from 22,461,391 stock cycles to 9,759,302 selected cycles and inferred 365.3150 to 161.7117 ms. This uses the archived seed-derived medians of 61.485 and 60.35 MHz. The 1.5945× portfolio entry uses the transfer study's published 61.48 MHz stock convention. Recomputing the optimized-baseline comparison with the seed-derived stock median gives 1.5943×. The original-stock comparison changes both firmware and hardware and stays outside the portfolio aggregates. [CRC32 clocks and controls](../optimized-transfer/crc32.md) · [CRC32 receipt](../optimized-transfer/crc32.json)

## Comparable archive replay under a +250 LUT4 cap

All eight original programs share one replay protocol and one cap. Each of the three primary policies could request up to three physical singletons per program and reached the same fastest measured feasible endpoint within the archived shortlist. Matmult-int had an empty executable shortlist and used stock. The aggregate uses the published precision of the archived program ratios. [Shortlist replay protocol and decisions](../build-acquisition/README.md)

| Program | Verified speedup |
|---|---:|
| AHA-Mont64 | 1.1198× |
| CRC32 | 1.0661× |
| EDN | 1.0060× |
| Huffbench | 1.0037× |
| Matmult-int | 1.0000× |
| Nettle-AES | 1.1063× |
| Nettle-SHA256 | 1.0285× |
| WikiSort | 1.0023× |

## Regenerate the data

From the repository root, run the standard-library Python script against the committed receipts. The CSV includes the cohort name on every row. The JSON includes the program rows and aggregate statistics. [Script](summarize.py) · [Summary JSON](summary.json) · [Program CSV](programs.csv)

```bash
python results/cpu-node-pace/final-speedups/summarize.py
```
