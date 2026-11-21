# Stock-only screen for a +250 LUT4, two-attempt trial

**SGLIB is a candidate for measuring budget-screen transfer.** At +250 LUT4, frequency and the area-guided policies share attempt one and disagree on attempt two. The budget-aware second choice can tolerate just 0.415% clock loss on the cycle estimate, and the common first choice has greater estimated headroom. **PicoJPEG has 6.39% and 7.17% estimated timing headroom, with the same first two choices under all five policies.** The two workloads supply different pieces of evidence for a prospective comparison. Both were used in earlier isolated-area work. [Inventory](inventory.json) · [PicoJPEG requests](picojpeg-requests.json) · [SGLIB requests](sglib-combined-requests.json)

## Matched stock measurements

| Workload | Stock ROI cycles | Stock retired instructions | Finder formulas | Formulas with executed placements | Static legal site memberships with no executions |
| --- | ---: | ---: | ---: | ---: | ---: |
| PicoJPEG | 18,859,727 | 3,369,345 | 123 | 100 | 302 |
| SGLIB combined | 10,484,506 | 2,298,389 | 20 | 20 | 65 |

The pinned programs passed their original output checks on the existing PicoRV32 stock simulator with `ENABLE_MUL=1`, `ENABLE_DIV=1`, `FAST_MUL=0` and `FUSED=0`. The simulator harness counted cycles between stores; an observer linked against the same previously compiled core recorded instruction PCs between the matching CSR reads. Its complete stock result matched the uninstrumented simulator, and its counter matched the archived Spike counter. Re-extraction reproduced every archived maximum-four-operation finder record, including all 331 PicoJPEG and 39 SGLIB occurrences. Every candidate's labeled image matched the unmodified stock image byte for byte. Placement savings use the current rewriter's legally fused sites and the observed root-PC counts. The full traces established zero executions on each remaining legal static site. [PicoJPEG stock and sites](picojpeg-stock-and-sites.json) · [SGLIB stock and sites](sglib-combined-stock-and-sites.json)

The first PicoJPEG attempt to compare Spike and PicoRV32 executable images assumed the earlier one-byte patch used for UD. PicoJPEG replaces the four-byte `csrw mtvec,t0` with a same-width `nop`. The corrected check verifies the exact instructions and equality everywhere else. A serial bootstrap of the archived Spike tool had a 420-second build timeout. I stopped it during compilation, before the timeout, when the existing stock model offered a direct PC trace. Both full stock observers ran using software compilation/linking against existing model objects. No new RTL elaboration, modified-core execution, target-area measurements, routes, or model fits were performed. Full stock-plus-placement collection took 23.14 s for PicoJPEG and 9.10 s for SGLIB, including the observer link. [PicoJPEG trace](picojpeg-stock-window-pcs.u32.gz) · [SGLIB trace](sglib-combined-stock-window-pcs.u32.gz)

## Two-attempt comparison

All scores below use the existing top ten by finder rank after positive executed placement. Integrated predictions add the 45-LUT median overhead from the published archive after excluding each workload's full formula inventory and matching singleton core identities. There were 53 calibration cores for PicoJPEG and 57 for SGLIB. Break-even clock loss is estimated saved cycles divided by observed stock cycles. It describes a projection at equal clock, with no new routed frequency or measured candidate speedup. [PicoJPEG placements](picojpeg-placement.csv) · [SGLIB placements](sglib-combined-placement.csv)

| Workload and attempt | Formula | Executed sites | Estimated cycles saved | Resource / base217 integrated LUT4 point | Estimated tolerable clock loss |
| --- | --- | ---: | ---: | ---: | ---: |
| PicoJPEG 1, all policies | `srli(slli(add(in0,in1),16),16)` | 4 | 1,204,224 | +62.34 / +60.98 | 6.385% |
| PicoJPEG 2, all policies | `srli(slli(in0,16),16)` | 30 | 1,352,736 | +45.00 / +45.00 | 7.173% |
| SGLIB 1, all policies | `add(in0,slli(in1,2))` | 17 | 306,240 | +79.33 / +75.00 | 2.921% |
| SGLIB 2, frequency | `add(slli(srli(mulhu(in0,in1),4),2),srli(mulhu(in0,in1),4))` | 1 | 234,900 | +2,459.00 / +2,820.00 | 2.240% |
| SGLIB 2, area-guided policies | `slli(add(slli(srli(in0,4),2),srli(in0,4)),2)` | 1 | 43,500 | +76.80 / +73.08 | 0.415% |

For PicoJPEG the hot variable multiply had 64,512 verified potential removals and an estimated 2,644,992 cycles saved, but ranked sixth by the executed savings used here. Substituting estimated cycle savings as the **primary** order among resource-predicted fits reverses the same first two candidates. That would test a first-attempt change while using the same pair at two attempts. The common second formula already has an integrated archive receipt for another workload. [PicoJPEG requests and build identities](picojpeg-requests.json)

For SGLIB, both second choices have 8,700 verified removals. The predicted high multiplier cost causes the difference. Neither second candidate has an integrated archive receipt. The shared first instruction already has an integrated receipt from other workloads, excluded from the corresponding overhead calculation. A comparison could test whether the budget screen avoids a spent attempt and whether the feasible alternative helps if the shared first underperforms. Its maximum estimated gain at equal clock is about 1.0042×. [SGLIB requests and build identities](sglib-combined-requests.json)

Cached full336 features cover 123/123 PicoJPEG and 20/20 SGLIB formulas, including all shortlist entries. Among positively placed formulas, PicoJPEG shares 79/100 exact formulas and 82/100 exact selected-217 vectors with base training. SGLIB shares 16/20 by both measures. The top tens share 6 exact formulas and 7 vectors for PicoJPEG, and 8 of each for SGLIB. SGLIB also belongs to an already represented sorting and data-structure domain. An integrated test would be a workload replication of the budget screen with two previously unmeasured singleton identities. [PicoJPEG frozen base inference](picojpeg-base-predictions.json) · [SGLIB frozen base inference](sglib-combined-base-predictions.json)

## Other available workload evidence

- The historical Embench archive contains verified Spike discovery and isolated resource predictions for 11 programs outside the original hardware shortlist. Two have empty finder inventories. Four now have matched PACE stock and placement receipts. QRduino belongs to the previously completed matched pilot. UD has a useful high-multiplier disagreement but only 0.295% estimated clock tolerance for its better second pick. Minver, nbody, SLRE, cubic, and ST lack matched PACE stock cycles and placements here. [Embench records](inventory.json)
- The portable application archive retains original RV32 ELF and Spike traces for bitcount, isqrt, FFT, NDES, and H264 decode. It records the incomplete MPEG2 trace separately. The five pools describe original benchmark computation regions. They need matching PACE verification images, executed rewriter placements, stock counters, and compatible integrated points before the two-attempt comparison. Exact formula overlap and available trace counts are in the inventory. [Application provenance and files](../../../benchmarks/application-v8/README.md) · [Application inventory](inventory.json)
- The reachable guarded branch preserves 37 qualification records, 13 accepted, with leading prebuild cycle projections for lift (6.50%), PULPino Sudoku (4.54%) and G.723 encoder (4.22%). Those measurements belong to the guarded RV32I/-Os memory and core configuration. All three have earlier selection campaigns. The qualification archives supply original binary, stock profile, and public candidate receipts for their specific context. Their projections cannot act as PACE stock clocks or executed placements. Campaign directory names document exposure; candidate measurements from those campaigns did not enter the screen. [Guarded qualification inventory](inventory.json)

## Reproduction

Replay the saved stock evidence and rank with the existing frozen area model. Use the NumPy, SciPy, joblib, and scikit-learn versions recorded in `models/base/model.json`.

```bash
scratch=$(mktemp -d)
python -m unittest discover -s scripts/selection-iterations/workloads -p 'test_*.py' -v
python scripts/selection-iterations/workloads/inventory.py --output "$scratch/inventory.json"
cmp "$scratch/inventory.json" results/selection-iterations/workloads/inventory.json
for program in picojpeg sglib-combined; do
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    python scripts/selection-iterations/workloads/rank_embench_placement.py \
    --program "$program" --output "$scratch/$program-requests.json" \
    --base-output "$scratch/$program-base-predictions.json"
  cmp "$scratch/$program-requests.json" "results/selection-iterations/workloads/$program-requests.json"
done
```

To recollect, provide the authenticated xPack 15.2.0-1 tool prefix, pinned Embench checkout, existing stock `Vcore_top` and its previously compiled model objects and Verilator 5.053 include tree. This command dispatches stock firmware and an instrumented stock observer, then links labeled assemblies to check placement. Set a serial worker timeout as shown. Omitting the compiled-model arguments produces a conservative occurrence join with explicit unknown counts. That output cannot feed the full rank replay.

```bash
env -i PATH="$cross:/usr/bin:/bin" /usr/bin/timeout 110s \
  /usr/bin/python3 scripts/selection-iterations/workloads/collect_embench_placement.py \
  --program "$program" --work "$scratch/$program-work" --output "$scratch/$program-receipts" \
  --embench "$embench" --prefix "$cross/riscv-none-elf-" --simulator "$stock/Vcore_top" \
  --stock-model-directory "$stock" --verilator-include "$verilator_include"
```
