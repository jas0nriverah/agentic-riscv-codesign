# Spend the next label on a real selection decision

**Keep the default area model. Add an optional isolated mapping step when a constant multiplier enters the proposed build list.** In retrospective replay this recovered CRC32's best feasible instruction on build one at +500 LUT4. The next data-collection priority is a real program whose competing picks differ and whose predicted cycle savings could survive routing. The two known families that trigger the screen share a core, and a third family's distinct multiplier offers little timing headroom.

## What changed

The comparator is the previously frozen integrated-area and cycle-aware policy. Both policies get the same placeable shortlist, cap and allowance. The new policy maps only constant multiplies in the comparator's initial request prefix. It adds the existing program-held-out integration overhead to the isolated LUT count and reranks once. The key for sharing a probe contains its RTL, the mapping command, and the pinned PACE launcher, Yosys and ABC executable hashes. An unavailable or failed probe keeps the original point. Historical isolated labels of the target program are never supplied as probes. [Protocol](protocol.md) · [Implementation](../../scripts/constant_multiply_probe.py)

| Program and integrated cap | Previous result | With targeted mapping |
|---|---|---|
| CRC32, +500, one build | Over budget, stock at 1.0000× | Feasible 1.0661× on build one |
| CRC32, +500, three builds | 1.0661× on build two | 1.0661× on build one |
| CRC32, +750, one or three builds | 1.4388× on build one | Same 1.4388× on build one |
| WikiSort, +500, three builds | 1.0023× on build three | 1.0023× on build two |
| qrduino, +250, first three requests | Three shared picks | Same order, zero probes |

One 2.15-second native map measured **592 isolated LUT4** on the PACE toolchain. The prior structural-plus-overhead estimate was **+300**. Substituting the new map plus the held-out 46-LUT overhead yielded **+638** against the archive's **+624 integrated LUT4**. The older isolated mapping on a different toolchain gave 574. The protocol charges an isolated probe separately from a full routed build. Across the 64 scenarios there were six cold probe requests, all for the same RTL. The experiment physically mapped it once. The qrduino check reuses its frozen three-build requests. [Mapping receipts](probes) · [Prior hardware and qrduino measurements](../pace-cycle-selection/README.md)

Across 32 program–cap scenarios at each allowance, oracle hits went from 27 to 28 with one build and held at 31 with three. One-build improvements over stock went from 23 to 24. One-build over-budget attempts went from one to zero, and three-build over-budget attempts went from two to zero. All three-build endpoint speeds stayed the same, and one additional feasible-but-slower instruction was tried. Each policy still spent 28 and 84 integrated opportunities across the respective scenarios. All performance figures refer to the provisional PicoRV32 configuration `ENABLE_MUL=1, ENABLE_DIV=1, FAST_MUL=0`. [Every pick and outcome](decisions.json)

The 348 program–candidate entries contain six qualifying program–formula pairs. Only two have executed placements, and these are the same multiplier in CRC32 and WikiSort. The one-build residual gaps are EDN at +100 (0.0060×) and WikiSort at the three larger caps (0.0023× each). EDN's best +93 core was screened at approximately +121. In WikiSort, the unsuccessful pick and the best pick both cost +51. The unsuccessful one saved more cycles but routed at 60.43 MHz against 62.23 MHz for the winner, with stock at 61.48 MHz. More isolated-area accuracy alone cannot distinguish those two outcomes. These denominators come from a preselected shortlist. [Archive outcomes](../pace-hardware-selection/candidates.json) · [Original estimates](../pace-cycle-selection/points.json)

## Independent application check

Of the 11 additional Embench programs with transfer or final discovery inventories at `b64716a2`, only UD contained a distinct qualifying multiplier. It ranked 37th in the finder. On PACE, all 38 candidate records reproduced and six candidates had executed fusible sites. The revised selector requested `mul(in0,addi(0,84))` second at +250. Placement-aware frequency requested `add(addi(in0,-4),in1)` second. Both remove an estimated 1,478 retired instructions, with estimated savings of 56,164 and 1,478 CPU cycles respectively. The independent isolated map took **0.82 s** and measured **152 LUT4**. The pre-build integrated estimate rose from +170.8 to +198, with identical requests before and after the probe. There is no measured integrated area, clock or program speedup for these UD picks. [Pre-map requests](ud-before-map.json) · [Final requests](ud-requests.json) · [Executed placements](ud-placement.csv)

The unmodified UD program verified at **19,017,620 Verilator cycles** and **3,198,435 retired instructions**, matching Spike's counter. With positive estimated savings `s` and stock cycles `B`, break-even requires the routed clock to retain at least `1 − s/B` of stock. The UD multiplier can tolerate only **0.295%** clock loss on that estimate. For context, the median clamped clock loss across the 60 distinct archive cores is **3.17%**. Only 16 of 60 fell within UD's tolerance. This is a description of other cores and routes, not a probability for UD. Stock execution and two isolated maps were the only new hardware-related measurements in this study. [Matched stock and trace receipt](ud-stock.json)

## Where 10,000 circuits fit

Scoring 10,000 generated circuits creates predictions. Training and evaluation still need independent labels. Even measuring all 10,000 isolated circuits would leave executed placement, integrated area, program cycles and routed frequency unobserved. The repository already has a relevant scale-up experiment. Adding 64 targeted synthetic labels improved fresh synthetic MAE by **29.36%**, while fresh budget-error counts stayed the same and two development budget checks regressed. This result argues for collecting labels where a decision can change. [Synthetic coverage experiment](../targeted-coverage/README.md)

**Next experiment.** Collect baseline traces, placements and stock cycles from additional real program families. Compute ordered requests and break-even clock loss before building anything. Prioritize a family outside policy design where frequency and the revised policy choose different instructions early and the predicted gain can survive a meaningful clock drop. Use the observed clock distribution to prioritize measurement, not as a hard rejection rule. Freeze +250 extra LUT4 and two attempts per policy, share identical picks, then measure integrated LUT4, cycles, and ten-seed Fmax. Judge the result by verified feasible timing-adjusted speedup and total measurement time. This tests policy selection on a deliberately informative case and cannot estimate population win rate.

A 10,000-circuit synthetic pool becomes useful if repeated real misses identify a missing circuit family. Deduplicate by RTL and operator template, use the model to shortlist diverse cases near the affected budget, synthesize that small labeled batch and retain an independently sampled control. Promote a change only when it improves decisions on held-out real programs. No model weights or synthetic acquisition inputs were changed here.

## Reproduction

The replay below reads committed isolated-map receipts and historical integrated outcomes. It requires Python 3.11 and the full Git history. On a PACE CPU allocation, a separate empty cache plus `--yosys /path/to/oss-cad-suite/bin/yosys` runs missing probes under the recorded tool pins. The underlying mapping command uses the default HX logic-cell flow. [Yosys iCE40 implementation](https://github.com/YosysHQ/yosys/blob/af9f71e51/techlibs/ice40/synth_ice40.cc)

```bash
out=results/pace-targeted-area
python3 scripts/replay_cycle_selection.py screen-replay --probe-cache "$out/probes" --output /tmp/pace-screen-decisions.json
cmp /tmp/pace-screen-decisions.json "$out/decisions.json"
python3 -m pytest -q tests/test_constant_multiply_probe.py tests/test_cycle_selection.py tests/test_hardware_shortlist_replay.py tests/test_qrduino_pilot.py tests/test_candidates.py tests/test_tracing.py
```

To reproduce the UD recommendations, use its committed placement, the frozen discovery study's two predictions and the verified stock cycle count.

```bash
work=$(mktemp -d)
for model in v1 resource; do
  git show "b64716a2:results/2026-10-13-prospective/transfer/inference/$model.json" > "$work/$model.json"
done
python3 scripts/replay_cycle_selection.py rank --program ud --cap 250 --builds 3 \
  --placement "$out/ud-placement.csv" --original-points "$work/v1.json" --resource-points "$work/resource.json" \
  --probe-cache "$out/probes" --stock-cycles 19017620 --output "$work/requests.json"
cmp "$work/requests.json" "$out/ud-requests.json"
```

The placement pass used the previous PACE toolchain and Embench checkout with `PROGRAMS=ud SRC_ud=ud/libud.c CANDIDATE_MAX_SIZE=4 RISCV_PREFIX=riscv-none-elf-`. It generated the stock Spike stream, finder JSON and assembly, then ran `hw/engine/placeability.py` with the benchmark's existing compile and link flags. Stock simulation reused the verified stock Verilator executable. [Environment and executable identities](../pace-cycle-selection/native/environment.json) · [Test results](tests.txt)
