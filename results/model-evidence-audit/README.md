# Where ISAForge can improve

**The area estimator is ahead of the hardware selector that uses it.** A new single-fit transfer control using 746 synthetic examples, the existing 217 features and the existing forest settings achieved **2.20 LUT4 mean absolute error per distinct core** on the 59 covered hardware-shortlist formulas. The frozen structural-resource estimator used by the selector scored **14.67** on those same formulas. With the same integration overhead and ordering, both found the best feasible instruction on **27/32 one-build decisions**. The tree recovered a CRC32 win and lost a WikiSort win. The present targeted-mapping policy reaches 28/32. The selector now accepts the frozen forest’s estimates as an optional comparison before a build. The next investment is to test whether its cost and predicted cycle savings justify a build on a real workload where the policies disagree.

All hardware results here use the provisional PicoRV32 configuration **ENABLE_MUL=1, ENABLE_DIV=1, FAST_MUL=0** and a stock fallback of 1.0×. Timing-adjusted speedup is (stock cycles / candidate cycles) × min(1, candidate median MHz / stock median MHz), with ten routed seeds per core. The 32 scenarios reuse eight programs at four caps. The underlying shortlist has 70 rows, 60 distinct routed cores, seven nonempty programs and one empty program. Results on this selected archive do not estimate performance across unseen workloads. [Raw diagnostics and per-decision counterfactuals](diagnostics.json) · [Original archive and conventions](../pace-hardware-selection/README.md)

## 1. Which area model was actually tested?

The released isolated-area predictor is a 300-tree ExtraTrees regressor using 217 descriptors of generic logic, including original and normalized graphs, their differences and mapping descriptors. Earlier hardware policies used frozen historical isolated-area points or a structural-resource ridge plus an integration offset. The +300 CRC32 estimate belonged to that latter pipeline. Switching between these results without naming the predictor gives the wrong explanation of the error. Extracting the forest's features also has a cost on a new program. This study uses cached features, so its results cannot establish a cold-time advantage over the 2.15-second isolated map. [Model definition](../../docs/model.md) · [Descriptor implementation](../../isaforge/mapping_features_v6.py) · [Measured probe](../pace-targeted-area/README.md)

The existing forest training data contain the exact formulas for **47/60 cores or 53/70 program memberships**. Its archived grouped-out-of-fold CRC32 prediction is **575.70** against 574 isolated LUT4. The enclosing expression `add(mul(in0,addi(lui(1103515648),-403)),in1)` occurs in a different fold and therefore participates in training for that prediction. Group separation protects the declared identities but can leave the same arithmetic subexpression and constant in another group.

To measure transfer under stronger exclusions, I declared one control before fitting. I removed all workload-containing groups and groups matching any eight-program inventory formula, its combined normalized identity or its available 217-vector. This left **746 synthetic rows in 347 groups**. I used the recorded forest configuration and library versions, unchanged feature names, the original-graph zero override, one CPU worker and one fit. The historical cache has pre-build vectors for **301/309 inventory formulas and 59/60 shortlisted cores**. The one unmatched shortlisted formula retains the policy's existing unknown-area behavior. This test also changes training size and distribution. It does not isolate the marginal effect of excluding workload examples. The archive, especially CRC32, was known at design time. [Prespecified protocol](transfer-protocol.md) · [Frozen predictions and training fingerprint](transfer-predictions.json) · [Reproduction code](../../scripts/fit_workload_excluded_control.py)

| Common comparison set | Original historical point | Structural resource | Existing forest, grouped out-of-fold | Workload-excluded forest |
|---|---:|---:|---:|---:|
| 47 cores with all four estimates | 22.45 | 17.50 | 2.34 | **2.17** |
| All 59 covered shortlist cores | 19.92 | 14.67 | unavailable for 12 | **2.20** |
| 12 covered cores absent from base training | 10.01 | 3.61 | unavailable | **2.29** |

Values are isolated-area MAE in LUT4. Each distinct formula counts once after averaging its absolute errors across member programs. Frozen historical estimators have different training sets and split rules. This compares available decision inputs and cannot attribute all of the gain to one architectural change.

For CRC32 the control predicted **563.68 isolated**, or **+609.68 integrated** after adding 46. That correctly prioritized the +624 core at +750 and deprioritized it at +500. At +500 it found 1.0661× on the first build versus 1.0000× for the resource policy. At WikiSort +100, the resource estimate had accidentally deprioritized a slow instruction. The improved area point restored it to first place and the verified result fell from 1.0023× to stock. All three-build endpoints tied. Better area accuracy can remove a helpful ranking accident.

## 2. What is the training set teaching?

| Frozen panel | Base MAE, LUT4 | Mean prediction minus actual | Circuits with any error at 32/64/128 LUT4 | Interpretation |
|---|---:|---:|---:|---|
| Synthetic benchmark, 192 | 32.16 | +19.54 | 34 | Two arithmetic strata account for most error |
| Application transfer, 327 unique | 0.83 | +0.01 | 9 | Strong exact-feature support and many zero-area cases |
| Arithmetic stress, 32 | 15.52 | +15.34 | 4 | Almost entirely overprediction in this panel |
| Fresh feature-selection validation, 40 | 15.46 | −7.27 | 13 | Sign reverses. Masked variable shifts are underpredicted |

**Error is concentrated and bidirectional.** On the 192-circuit benchmark, multiplication and arithmetic chains contain 48 circuits, or 25% of the panel, but contribute **77.6%** of absolute error. The worst single case multiplies a subexpression containing OR/subtraction by a shifted operand, with signed/unsigned high-product semantics. The prediction was **1,538.85 LUT4**, actual **357**. That one case supplies **19.1%** of panel error and lies comfortably above every isolated cap. On the fresh 40, a masked variable shift inside an XOR was predicted at **72.85** against **125**. These demand different examples and features. A global correction for bias would push one population in the wrong direction.

**Application accuracy needs an overlap breakdown.** Of 327 original application circuits, 105 had exact training formulas, another 74 had a new formula but an exact 217-vector in training, and 148 had a new vector. The first 179 had zero base prediction error. The latter 148 had **1.84 LUT4 MAE**. The same algorithm family can produce several new vectors. The application panel also has 99 zero targets, 521 overlapping program memberships and a zero-area case carrying one fifth of the primary family mean. The coverage model's pooled MAE improves marginally (0.8330 to 0.8320) while its family-macro MAE worsens (0.5066 to 0.5252). [Panel definitions](../../docs/benchmarks.md) · [Matched observations](../summary.json)

**Different feature counts alone have limited support.** The 1,665 training formulas have 1,278 unique 217-vectors. Only four duplicated vectors have inconsistent observed LUT labels, eight rows total, and each discrepancy is one LUT. None straddles 32, 64 or 128. This empirical collision floor is specific to the training set and says little about missing arithmetic regimes. The grouping audit found 13 formerly split components touching 539 rows. The repaired split has zero such components. Selected128 improved grouped development MAE across seeds, but fresh MAE worsened from 15.46 to 16.94 and budget decisions also regressed. [Grouping audit](../feature-comparison/grouping-audit.json) · [Seed stability](../selection-stability/README.md) · [Fresh validation](../selection-validation/README.md)

**Resource type matters.** The largest application error is `or(sltiu(in0,1),sltiu(in1,1))`: 44.66 predicted versus one mapped LUT4. Its archived isolated synthesis reports **62 carry cells**. For the LUT estimator, that is a real 43.66-LUT overestimate. For hardware selection, one LUT gives an incomplete picture of the resources used. A credible representation experiment would distinguish carry-chain use, effective operand width, and signedness before adding more generic descriptors. Validate separately on different multiplier constants and control/carry templates. [Archived resource labels](https://github.com/jas0nriverah/agentic-riscv-codesign/blob/b64716a2b94b332fdbced677869620bb949c073d/results/2026-10-19-v11e-frozen-comparison/measurements/attempt-0000/labels.json)

## 3. What to label with a fixed budget

![Left, share of isolated area error by circuit stratum. Right, budget errors recovered by two retrospective acquisition rules.](error-budget.svg)

I simulated labeling one fifth of each panel, rounded up. One rule queries the closest base prediction to any of the three physical isolated caps. The other queries the most distant circuit from its nearest training vector, using RMS distance on the 217 dimensions with nonzero training variance, standardized by training standard deviation. Ties use candidate ID. Both rules select using only available inputs. Labels score discovery yield afterward. Count each circuit with any cap mistake once.

| Panel | Labels spent | All circuits with a cap mistake | Closest to a cap found | Farthest from training found | Expected from uniform sampling |
|---|---:|---:|---:|---:|---:|
| Synthetic 192 | 39 | 34 | **18** | 4 | 6.91 |
| Applications 327 | 66 | 9 | **6** | **6** | 1.82 |
| Arithmetic 32 | 7 | 4 | **4** | 0 | 0.88 |
| Fresh features 40 | 8 | 13 | **7** | 2 | 2.60 |

Distance still found **larger numerical errors**. On synthetic 192, the distant sample averaged **61.08 LUT4** absolute error versus **8.33** for the near-cap sample. On fresh 40, the near-cap sample averaged only **0.18 LUT4** error and contained seven decision mistakes. A sub-LUT error can flip a decision when the actual label equals the cap. These are retrospective acquisition yields; no model was retrained on these selected labels. They are evidence for using separate queues for budget-sensitive and large structural errors, with a randomly selected control to measure selection bias.

## 4. What previous interventions establish

| Intervention | Evidence that should carry forward |
|---|---|
| Mapping features and selected subsets | The base beats dual-graph on the matched synthetic 192. Stable selected-feature development gains still failed fresh transfer. Keep the 217 comparator for every new experiment. [Feature study](../feature-comparison/README.md) |
| Additional targeted examples | 64 additions improved fresh synthetic MAE by 29.36%, left fresh budget counts unchanged and regressed two retained checks. Guarded and signed revisions improved separately frozen synthetic accuracy while preserving the same budget outcomes. Useful for point estimation within those scopes. [Targeted](../targeted-coverage/README.md) · [Guarded](../guarded-revision/README.md) · [Signed](../signed-refinement/README.md) |
| Releasing budget guards | On a fresh 40 at +128 isolated, false accepts fell from 11 to 3 at the cost of a new false rejection. The subsequent median repair fired on zero fresh cases, then a targeted activation challenge recovered eight rejections and introduced two false accepts. Report detector activity and both error types. [Release](../budget-release/README.md) · [Repair](../boundary-repair/README.md) · [Challenge](../boundary-challenge/README.md) |
| Refinement, abstention and corroboration | Refinement passed its selected active cases and failed the general panel. A guard blocked one unsafe case but failed broader/unsupported cohorts. Later corroboration lost established repairs. Use family-level tests and general controls alongside selected activations. [Refinement](../boundary-refinement/README.md) · [Abstention](../boundary-abstention/README.md) · [Corroboration](../boundary-corroboration/README.md) |
| Direct feasibility and sharing coverage | The augmented classifier passed 22 consumed panels. It introduced three false accepts on fresh active cases and a false rejection on fresh sharing cases. Adding coverage accepted 62/62 required cases while failing four protected rejection targets. The last fresh cohort completed only 16/55 labels, so it supplies no whole-cohort score. [Feasibility](../boundary-feasibility/README.md) · [Coverage](../control-sharing-coverage/README.md) |

These panels have different selection rules, targets and reused controls. Combining their percentages into a learning curve or a single pooled validation score would hide the tradeoffs.

## 5. What a perfect model could recover on the existing hardware shortlist

Each diagnostic starts from the same pool, fixed budgets, tie-breaking and stock fallback. For the current policy and the diagnostic replacements, the pre-build probe requests remain fixed at the original request prefix. Perfect-area and perfect-time rows use hidden outcomes only to quantify opportunity. The workload-excluded control and its structural comparator use identical overhead, ordering and no targeted probe.

| Information used to order attempts | At shortlist oracle, one / three builds | Beating stock, one / three |
|---|---:|---:|
| Structural resource estimator, no probe | 27 / 31 | 23 / 28 |
| Workload-excluded 217 estimator, no probe | 27 / 31 | 23 / 28 |
| Current resource policy with targeted map | 28 / 31 | 24 / 28 |
| Exact integrated area, current merit ordering | 28 / 32 | 24 / 28 |
| Estimated saved cycles as primary rank, current screen | 28 / 31 | 25 / 28 |
| Exact saved cycles as primary rank, current screen | 28 / 31 | 25 / 28 |
| Exact timing-adjusted rank, current screen | 31 / 31 | 28 / 28 |
| Exact area and timing, hindsight oracle | 32 / 32 | 28 / 28 |

For context, placement-aware frequency reaches the oracle in 24/32 one-build and 29/32 three-build scenarios. Its CRC32 pick at +750 yielded 1.0574× after one attempt and 1.4388× after three. The current cycle-aware selector found the same +624 instruction first. All programs used the same caps and build allowances. [Per-program hardware replay](../pace-cycle-selection/README.md)

Perfect integrated area alone helps EDN +100 and hurts WikiSort +100 when merit ordering stays fixed. Exact saved-cycle ordering and estimated saved-cycle ordering produce the same endpoint speeds at every cap/allowance here. The achievable one-build gains above the current screen are **0.0060× on EDN +100** and **0.0023× on WikiSort at +250/500/750**. Three builds leave just **0.0010×** on EDN +100. These eight programs have little remaining headroom *within their measured shortlists*. A useful gain on a different family has more evidential value than optimizing another decimal here.

**Separate integration from isolated cost.** On the 59 matched cores, the observed integrated delta minus historical isolated area ranges from **6 to 132 LUT4**, median **46**. This includes cross-tool effects. With even a perfect isolated LUT count plus the existing leave-program-out overhead, four truly feasible rows would still be screened over +100. For EDN's winner the true isolated count was 49, delta +93. The workload-excluded forest estimated 57.66, or +102.66 with overhead. At +100 the area and integration errors are on the scale of the remaining decision. Report false accepts and false rejects against actual integrated deltas at every cap.

**The software baseline can also improve.** On WikiSort the current first pick at the three larger caps combines `addi sp,sp,-16` and `addi sp,sp,16` in `TestCompare`. The composition returns the original register value modulo 32 bits. It executed 19,793 times, cost +51 integrated LUT4, reduced 6,916,129 cycles to 6,896,336 and routed at 60.43 MHz, yielding **0.9857×**. Before spending hardware on that expression, test eliminating it in software under a verified register/stack liveness check. The fused-site receipt establishes the opportunity. A compiler-only rewrite still needs program-output and cycle verification. [Exact instructions and site receipt](../../hw/engine/results/builds/4ceca1e6e8b1.json)

**Recover evidence already paid for.** Matching every available clean single-instruction build against the entire eligible placement inventory recovers **nine additional program–candidate outcomes** beyond the 70 shortlist rows. Verified executions and instruction savings match the placement data. The best extra result is WikiSort rank 88 at **1.0002× and +45 LUT4**. None improves its program's existing oracle at any declared cap. These observations cost zero new hardware builds and remain outside the original evaluation pool. Of the 213 eligible program–candidate rows, 134 still lack a result in this matched singleton join. Their value is unknown. [Extra receipt identities and scores](diagnostics.json)

## 6. Clock quality and measurement design

Of 68 rows with published cycle-only speedup above one, 24 were below stock after the repository's clock adjustment. Only **10 of 600 reported critical arcs** crossed the custom unit, all on a single core. A formula-depth-only Fmax model would miss clock changes elsewhere in the integrated core. This count identifies path membership and does not establish the cause of every change.

I also recomputed performance with matched seed subsets, using the same stock and modified-core seed numbers. Across 60 cores the median ten-seed clock span within a core was **5.40 MHz**. Ranking the 60 median clocks on odd versus even seeds gave **Spearman 0.688**. For 57/70 program–candidate rows, the direction relative to stock differed across at least two individual seed comparisons. The best feasible formula or stock choice changed between five-seed halves in **16/28** nonempty program–cap scenarios, concentrated in EDN, Huffbench, nettle-sha256 and WikiSort. CRC32 was stable across the halves. Choices made on the odd half and valued on the even half had a largest fallback-adjusted gap of **0.0296×**. These are sensitivity checks on the ten archived, rounded seed reports. The official endpoint still uses the clamped ratio of ten-seed medians. Five-seed sensitivity is neither a calibrated probability nor a substitute scoring rule.

For a candidate predicted to save s out of B stock cycles, the largest tolerable clock loss is s/B under this timing convention. UD's prospective multiply-by-84 estimate tolerates only 0.295%. The measured qrduino winner tolerated more, reached 1.0239×, and both primary policies chose it first. A fitted Fmax model needs enough **distinct cores**, consistent toolchains and validation with held-out cores. Counting a core's program memberships or routing seeds as independent training examples would inflate the evidence. [UD stock check](../pace-targeted-area/ud-stock.json) · [Matched PACE pilot](../pace-cycle-selection/native/pilot.json)

## 7. The implemented change and the next experiment

The ranking command now consumes an ordinary frozen-base prediction receipt through `--base-shadow-predictions`. It joins by program, canonical formula and candidate ID, records the input hash and any missing shortlist points, and applies the existing held-out integration offset. It outputs the forest's isolated and integrated estimates and, when stock cycles are supplied, the break-even clock loss alongside the other policies. This optional policy runs before the candidate build. The single-fit transfer control above was used for diagnosis only. [Ranking implementation](../../scripts/replay_cycle_selection.py) · [Standard frozen predictor](../../scripts/predict.py)

I exercised the normal prediction and ranking commands on the six executed UD candidates with cached descriptors. At +250 the frozen forest chose the same three candidates in the same order as the structural selector. For multiply by 84, the estimates were 153 isolated and +199 integrated, versus 152 in the prior PACE isolated map and +170.83 from the structural model. The forest trained on five of these six formulas, including this multiplier. This checks the connection to the selector. UD has no integrated performance measurements for these instructions. [Frozen-model inference](ud-base-predictions.json) · [Ordered UD requests](ud-shadow-requests.json)

1. **Use the new side-by-side ranking on real workloads.** Record the cost of feature extraction, the predicted additional CPU LUTs, distance to the cap, executed cycle savings, break-even clock loss and any cheaper software implementation. Retain the existing map-on-demand comparator. A useful first concrete test is WikiSort's software identity rewrite. It costs no FPGA label to determine whether that build opportunity should exist.
2. **Spend the next integrated labels on disagreements with timing headroom.** Choose an unseen program family where frequency and the shadow policy choose different early builds and the expected gain could survive realistic clock movement. Freeze +250 integrated LUT4, two builds per policy, shared builds measured once, stock at 1.0× and ten routing seeds. Count feature, probe, route and verification time. Primary outcome is best verified feasible program speedup by build one and two. A tie is evidence about that family.
3. **Use 10,000 synthetic circuits as a candidate pool when there is a named error to address.** For isolated MAE, target effective-width and signed high products, cancellation and carry-backed comparisons. For budget decisions, oversample near-cap disagreements in families seen at executed sites, with a random control and both sides of the relevant cap. Split by application family and by shared arithmetic subexpression/constant, normalized identity and representation. Reserve whole families before selecting labels. Count duplicate RTL once. Measure a small first batch, evaluate on untouched families, and scale only if it repairs decisions per label or per CPU-hour. Predicted pseudo-labels cannot independently validate the predictor that supplied them.

One implementation can report separate improvements for isolated prediction and integrated selection. Promotion for the hardware task requires the latter. The one-fit result justifies using the modern model in that prospective comparison. It does not justify replacing the default model or launching a larger fit search.

## Reproduction

Source checkpoint `45d8ea3f8abd1c2fb3cc321ff840a79e1a5445ff`. All primary diagnostics reuse committed receipts. The transfer fit ran on one CPU worker in ICE job 7205838 with Python 3.12.5, the four pinned numerical package versions and the recorded solver. The complete transfer-fit command took 5.85 seconds elapsed, 5.14 seconds user CPU and 0.24 seconds system CPU with cached features. It used the V6 estimator recipe without loading or changing production weights. No new hardware labels or acquisition-experiment labels were used. The new diagnostics are retrospective except for freezing the single fit's exclusions and settings before scoring.

```bash
python scripts/reproduce.py --check
python scripts/audit_model_evidence.py --output /tmp/isa-diagnostics.json
# Optional plot with matplotlib
python scripts/audit_model_evidence.py --output /tmp/isa-diagnostics.json --figure /tmp/isa-error-budget.svg
# Optional one-fit reproduction into a new file, using the versions in transfer-predictions.json
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python scripts/fit_workload_excluded_control.py --output /tmp/isa-transfer.json
```

For a new program, pass candidate rows with `benchmark`, `candidate_id` and `formula` to the standard predictor. A compatible cache supplies the full 336-column vectors. Without a cache, its pinned native feature extractor is required. To reproduce the UD ranking from its frozen inference receipt:

```bash
work=$(mktemp -d)
for model in v1 resource; do
  git show "b64716a2:results/2026-10-13-prospective/transfer/inference/$model.json" > "$work/$model"
done
python scripts/replay_cycle_selection.py rank --program ud --cap 250 --builds 3 \
  --placement results/pace-targeted-area/ud-placement.csv --stock-cycles 19017620 \
  --original-points "$work/v1" --resource-points "$work/resource" \
  --base-shadow-predictions results/model-evidence-audit/ud-base-predictions.json --output "$work/requests.json"
cmp "$work/requests.json" results/model-evidence-audit/ud-shadow-requests.json
```

The diagnostics require NumPy and the Git objects for the historical labels. The fit additionally requires the recorded scikit-learn, SciPy, joblib and z3-solver versions. Per-set joins, errors, probe sources, actual hardware identities, seed comparisons and all ordered attempts are in the machine-readable outputs. [Diagnostic script](../../scripts/audit_model_evidence.py) · [Transfer predictions](transfer-predictions.json) · [Checks](checks.txt)
