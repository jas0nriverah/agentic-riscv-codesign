# Native SHA-256 hardware measurement

The experiment rebuilds three matched PicoRV32 cores on one CPU from the existing allocation. It evaluates only Embench nettle-sha256. The same software toolchain, stock image, iCE40 HX8K-CT256 pins, 12 MHz constraint, and nextpnr seeds 1–10 apply to all three. The stock core and the two singleton cores use the frozen sequential multiplier and divider configuration. The modified cores use the same registered PCPI response. [Protocol](../protocol.json)

The runner measures the stock image on the stock core and on each modified core, verifies the fused image and the retirement delta, checks all singleton RTL microtests, maps to count integrated `SB_LUT4`, and routes each semantically verified candidate within +250 LUT4. The marked binaries must match the stock binary. The engine report reconciles the rewritten locations and their run counts with the stock trace. The official score uses full-precision medians. The receipt also records the historical score convention with the stock median rounded to two decimals and the final score rounded to four. [Runner](../../../scripts/pace-sha256/measure.py)

Each phase times a serial Make invocation and its prerequisites. The phase wall clock uses a monotonic timer. User and system CPU seconds are the increments in child-process resource usage. `stage_totals` sums the measured target invocations before rounding. `measurement_elapsed_s` includes the intervening receipt, check, and reporting work. Tool provisioning, program preparation, extraction, and evidence packaging are outside those timers. The runner snapshots the receipt after every stage and every routed seed.

## Result

| Core | Verified cycles | Integrated LUT4 | Median Fmax | Speedup over matched stock |
|---|---:|---:|---:|---:|
| Stock | 20,276,586 | 2,439 | 62.915932 MHz | 1.0000× |
| Incumbent fragment | 19,060,586 | 2,518 (+79) | 59.040632 MHz | 0.9983× |
| Full Sum1 | 16,202,986 | 2,518 (+79) | 62.491129 MHz | **1.2430×** |

Both modified cores matched all 24 executed placements and passed the engine checks. Sum1 removed 4,073,600 cycles and 608,000 retired instructions. All ten routes for both candidates ended their critical path at the PicoRV32 `mem_do_rinst` register. Neither candidate's datapath appeared on its critical paths. [Measurement receipt](measurement.json) · [Raw nextpnr reports, Yosys netlists, images and logs](raw-evidence.tar.xz)

The timed driver used 813.57 seconds of elapsed time and 803.95 child CPU seconds, with all 30 routes completed. The Make targets used 812.99 seconds in total, of which 692.37 seconds were seed routes. The existing allocation required no additional queue wait. [Allocation receipt](../allocation.json)

## Reproduction

Use the paths prepared in the [setup evidence](../setup/) and a fresh work and log directory on an authorized CPU allocation. The recorded protocol pins allocation 7241215. A future replication needs its own allocation receipt and frozen protocol. From the repository root, run the following with the prepared `tools` and `software` directories, a CPU from the verified allocation, and an unused `output` path.

```bash
module load python/3.11.9
run=$(mktemp -d)
mkdir "$run/work"
git archive 2425b99e | tar -x -C "$run/work" Makefile hw src benchmarks
taskset -c "$cpu" python3 -B scripts/pace-sha256/measure.py \
  --allocation "$SLURM_JOB_ID" --work "$run/work" --logs "$run/logs" \
  --cad "$tools/oss-cad-suite" \
  --cross "$tools/xpack-riscv-none-elf-gcc-15.2.0-1/bin" \
  --embench "$tools/embench-iot-0466a18e4f6b47e19598d7c6ba72916d54b68f65" \
  --stock-elf "$software/stock.elf" --stock-bin "$software/stock.bin" \
  --finder "$software/finder.json" --output "$output"
python3 -B scripts/pace-sha256/pack.py --work "$run/work" \
  --logs "$run/logs" --receipt "$output" --output "$run/raw-evidence.tar.xz"
```
