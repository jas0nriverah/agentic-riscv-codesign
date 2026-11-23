# Dedicated FPGA carry improves one instruction on two optimized programs

At **+154 integrated LUT4**, one new signed-16 multiplier implementation achieved **1.4763× on four-column matmult** and **1.4388× on FIR-unrolled EDN** against their optimized software running on stock PicoRV32. Both exceeded the predeclared 1.25× target. The same core on H.264 reached 0.99735×. The cached selector chose stock before that replay. [Frozen hardware comparison](protocol.json) · [Pre-replay choices](policy-decisions.json) · [Measured decisions](policy-outcomes.json)

| Program and firmware | Stock cycles | Custom cycles, either implementation | LUT carry vs stock | Dedicated carry vs stock | Selected at +250 |
|---|---:|---:|---:|---:|---|
| Typed four-column matmult | 21,012,342 | 14,020,342 | 1.0839× | **1.4763×** | Dedicated carry |
| FIR-unrolled EDN | 32,912,956 | 22,533,769 | 1.0564× | **1.4388×** | Dedicated carry |
| Original EDN control | 34,823,302 | 24,444,115 | 1.0303× | **1.4033×** | Dedicated carry |
| H.264, complete invocation | 203,300 | 200,792 | 0.73228× | 0.99735× | **Stock, 1.0000×** |

**The software baseline changes the matmult headline.** The original unblocked stock firmware took 26,300,272 cycles. Four-column blocking gives 1.2517× on the unmodified CPU. Pairing it with the dedicated-carry core gives **1.8478× over that original program**, or **1.4763× over the optimized software alone**. The 1.8478× calculation uses the archived original stock run, fresh stock clock, and freshly measured optimized custom cycles and clock. The archived software study checked the 46 timed output matrices. [Original program and software controls](../software/matmult-two-column.md) · [Four-column firmware](../software/matmult-four-column-typed.md) · [Matched hardware measurements](validation.json)

![Measured speedup at the +250 LUT4 cap. Dedicated carry wins on both optimized workloads and the original EDN control. Stock wins on H.264. The matmult panel also shows the gains over original unblocked stock firmware.](../../../docs/figures/pace/carry-outcomes.png)

[Measured comparison PDF](../../../docs/figures/pace/carry-outcomes.pdf) · [Measured comparison SVG](../../../docs/figures/pace/carry-outcomes.svg)

## What changed the selection

The previous implementation synthesized the carry operation of each bit into a general-purpose LUT. All ten of its limiting clock paths crossed those carry bits. Sixteen dedicated iCE40 carry cells removed the multiplier from the limiting path on **all ten routes**. Median routed Fmax rose from **45.5037 to 61.9752 MHz** against **62.9159 MHz** for stock. Integrated area fell from 2,609 to **2,593 LUT4** against 2,439 for stock. Both implementations produce identical verified program cycles and retirements. The 36.20% speedup over the previous implementation on each primary program is attributable to clock recovery. All ten paired seeds beat 1.25× on both primary programs. These results use Verilator program cycles and routed clocks on iCE40 HX8K-CT256 with sequential multiply, division enabled, fast multiply disabled and iterative shifts. The clamped median-clock rule, matching pins, 12 MHz constraint and seeds 1–10 are pinned in the protocol. [Implementation witness](../shared-serial-measurement/development/hard-carry.json) · [Per-seed physical data](physical.json)

The +250 cap admitted both designs. The stock-trace cycle estimates were exact for all three distinct firmware families in this check, including the H.264 regression. For that three-site H.264 patch, 132 verified products saved just 2,508 cycles. Stock and dedicated-carry kernel times were **3.2313 ms and 3.2399 ms** at the respective routed median clocks. The program outputs and all 21,133 instruction addresses and words matched their expected traces. [H.264 predeclared check](h264-protocol.json) · [Observer evidence](h264-replay.json)

One additional candidate build and one common stock build covered both primary workloads. Comparing both implementations from scratch would have required two distinct candidate builds. The LUT-carry comparator was already in the archive. The new selector uses known whole-core costs, correct per-implementation latency and counts of proved executable sites for a new firmware. H.264 used zero additional hardware builds. This development result does not estimate build savings for never-measured designs. The frequency and cycle-first rules picked the same instruction on typed matmult. [Earlier first-pick comparison](../narrow-multiply/typed-matmult-decisions.json)

In the earlier measured-shortlist replay, the three primary policies reached the same verified geometric mean at each recorded allowance across 32 program–cap trials. With up to three requests per trial, expected improvement spent 53 requests versus 84 for fixed point order. [Replay protocol and stage costs](../build-acquisition/README.md) · [Speedup and request cost PNG](../../../docs/figures/pace/build-allowance.png) · [PDF](../../../docs/figures/pace/build-allowance.pdf) · [SVG](../../../docs/figures/pace/build-allowance.svg)

Regenerate both figures from the committed receipts with Python and Matplotlib. [Plotting script](../../../docs/figures/pace/plot.py)

```bash
python docs/figures/pace/plot.py
```

## Reuse the measured cores

From the repository root with Python 3.11, the first command reproduces the committed recommendations without synthesis, routing, candidate cycles or an extracted hardware archive. The second command runs against a single compiler proof and the corresponding stock-only input. On new firmware, supply the generic finder's output and a matched stock receipt with the fields in the EDN example. The selector counts only proved sites. A verified alternative stock CSV must match the cached stock clock. [Stock-only input example](stock-input-edn.json) · [Finder](../../../hw/engine/find_signed16_multiply.py) · [Deployment command](../../../scripts/pace-research/shared_carry_policy.py)

```bash
d=results/cpu-node-pace/hard-carry
policy=scripts/pace-research/shared_carry_policy.py
python "$policy" --released-cache --cap 250 | cmp - "$d/policy-decisions.json"
python "$policy" --released-cache --cap 250 \
  --sites results/cpu-node-pace/narrow-multiply/fir-stock-width-sites.json \
  --prebuild "$d/stock-input-edn.json" "$(sha256sum "$d/stock-input-edn.json" | cut -d' ' -f1)"
```

## Measurement and audit

PACE allocation 7243955 on `ice-bw-cpu` provided 12 CPUs and 60 GB. Slurm step 7243955.5 ran the integrated campaign on CPU23 with a 30-minute limit. Its driver took **388.77 seconds wall** and **378.69 worker CPU seconds**. Routing took 282.38 seconds across the two cores. The allocation originally queued for 11 seconds; the run reused it without an additional allocation wait. The post-ranking H.264 check took 4.59 seconds on CPU25 using the retained simulator models. The unchanged stock netlist and all ten stock route reports matched their archived bytes. CPU time here measures the cost of evaluation. [Allocation and tool hashes](preflight.json) · [Earlier matched PACE throughput comparison](../optimized-transfer/throughput.md)

The authorized archive revision was `668c368f`, the previous result checkpoint was `ac17000d`, the plan was frozen at `743d93c5`, and the native driver at `5b233a22`. Replay the original measurement offline from the repository root. The compact archive includes mapped netlists, command logs, routed reports and retained simulators and observer inputs. [Raw bundle](raw-evidence.tar.xz) · [Checksums](SHA256SUMS) · [Regression results](tests.txt)

```bash
d=results/cpu-node-pace/hard-carry
w=$(mktemp -d)
bash "$d/replay.sh" "$w/audit"
```

For a native reproduction, unpack the preceding LUT-carry archive into a separate directory. On a matching free PACE allocation, set `cad` to the pinned OSS CAD Suite, `readelf` to the pinned RISC-V readelf, `baseline` to the unpacked archive and `cpu` to one allocated CPU. Run from job-local scratch for transient products with a durable new output path.

```bash
driver=scripts/pace-research/measure_hard_carry.py
taskset -c "$cpu" python "$driver" preflight --cad "$cad" --fir-readelf "$readelf" --baseline-evidence "$baseline"
taskset -c "$cpu" timeout -k 10s 1750s python "$driver" measure --cad "$cad" \
  --fir-readelf "$readelf" --baseline-evidence "$baseline" --output "$durable_new_dir"
```

## What would get the hardware gain to 1.8×

At the stock clock, the current 21-cycle instruction tops out at 1.4606× on optimized EDN and 1.4987× on optimized matmult. Reducing service latency can move those limits. An eight-iteration radix-4 Booth prototype mapped to **87 standalone LUT4, 54 flip-flops and 18 carry cells**. The RTL and mapped circuit each passed the same 4,145 signed multiplication and handshake cases. That is isolated evidence. Its integrated LUT delta, program cycles and routed Fmax remain unmeasured.

At the modeled 13-cycle service, 1.8× over optimized software would require **62.50 MHz on EDN** and **59.70 MHz on matmult**. The single next hardware comparison is this implementation against the verified dedicated-carry incumbent, with the same +250 cap, firmware, seeds and stock fallback. The useful endpoint is the measured program gain at that cap. Additional synthetic area predictions cannot establish its clock or latency. [Prototype RTL](../../../hw/engine/prototypes/pcpi_signed_mul16_booth.v) · [Isolated map, functional checks and projections](booth/isolated.json) · [Isolated protocol](booth/protocol.json)

To reproduce the isolated check with the same PACE CAD tools and any one allocated CPU:

```bash
timeout 120s taskset -c "$cpu" python scripts/pace-research/booth_mul16_area.py --cad "$cad" --work "$w/booth"
```
