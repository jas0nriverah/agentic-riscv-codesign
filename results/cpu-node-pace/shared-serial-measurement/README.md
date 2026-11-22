# A shared serial multiplier on optimized software

One integrated single-instruction build beat the strongest verified stock software on each of two program families at the declared **+250 LUT4** cap. Four-column matmult reached **1.0839×** and FIR-unrolled EDN reached **1.0564×**. The formula sign-extends the low 16 bits of each operand and multiplies them. The compiler replaces a scalar multiply only where it can prove both inputs fit. On typed matmult, placement-aware frequency and cycle-first picked the same eligible implementation. The result credits both policies with one request and gives no evidence that one needed fewer builds on this input. [Pre-build policy comparison](../narrow-multiply/typed-matmult-decisions.json) · [Protocol frozen at 7bb0f6c7](protocol.json)

| Firmware | Stock cycles | Serial cycles | Cycle-only | Timing-adjusted vs its stock firmware | Compared with fastest stock firmware in family |
|---|---:|---:|---:|---:|---:|
| **EDN, FIR unrolled** | 32,912,956 | 22,533,769 | 1.4606× | **1.0564×** | **1.0564×** |
| **Matmult, typed four-column** | 21,012,342 | 14,020,342 | 1.4987× | **1.0839×** | **1.0839×** |
| Original EDN control | 34,823,302 | 24,444,115 | 1.4246× | 1.0303× | 0.9738× |
| Two-column matmult control | 22,545,062 | 15,553,062 | 1.4496× | 1.0484× | 0.9771× |
| Untyped four-column matmult control | 21,012,342 | 14,020,342 | 1.4987× | 1.0839× | 1.0839× |

All results use PicoRV32 with sequential multiply and divide, `ENABLE_MUL=1`, `ENABLE_DIV=1`, `ENABLE_FAST_MUL=0` and iterative shifts. The two primary comparisons use identical software except for the proved replacement words. Verilator measured the full program window and checked the exit, original-firmware controls and retirement counts. Prior Spike checks validated the optimized program outputs and custom semantics. The FPGA target was iCE40 HX8K-CT256 with matching pins, 12 MHz constraint and routing seeds 1–10. Stock mapped to **2,439 LUT4** and the candidate to **2,609**. The matched ten-seed median clocks were **62.915932 and 45.503662 MHz**. The score multiplies the cycle ratio by the smaller of one and the candidate/stock median clock ratio. Stock remains available at 1.0×. [Verified runs and scores](validation.json) · [Optimized EDN functional checks](../software/edn-fir-serial-spike.md) · [Typed matmult checks](../software/matmult-four-column-typed.md)

## What limited the gain

The shared area estimate was +181 LUT4 and the matmult-excluded estimate was +182. Actual integration cost was +170. Both screens admitted the candidate at +250 and correctly deferred it at +100. The pre-build estimate of 19 cycles saved per replacement matched both programs exactly, across 546,273 EDN and 368,000 matmult executions. Neither the area estimate nor cycle ranking cost a build in this comparison. Clock degradation cost **0.4042× on EDN** and **0.4148× on matmult**, relative to their cycle-only scores. Paired single-seed diagnostics beat stock on eight of ten EDN routes and nine of ten matmult routes. The frozen decision uses the two medians. [First request](request.json) · [Verified attempt](history.json) · [Final live-selector decision](decision.json)

All ten modified-core synchronous critical paths traverse the multiplier carry logic. Median critical-path delay grew from 15.90 ns to 21.98 ns. A development variant now maps the 16 carry operations onto one dedicated iCE40 carry chain. Standalone mapping reduced the unit from 136 to **120 LUT4**, retained all 54 flip-flops, and preserved its ready cycle. Two formal checks and 4,145 mapped multiplication tests passed. The remaining engineering test is an integrated comparison of that single variant against the measured +170 core on the same software, cap and ten seeds. To reach 1.25× on both programs with unchanged cycles, its median clock would need to reach 53.845 MHz. Its integrated area and clock are open. [Per-seed critical paths](paths.json) · [Development evidence](development/hard-carry.json)

On the independent video-family transfer, the frozen compiler proof abstained. A separate post-transfer diagnostic certified three H.264 sites. Reusing the measured serial core saved just 2,508 cycles across 132 executions. The raw adjusted result was 0.7323×, so stock won at **1.0000×**. Reusing the routed result made this follow-up possible with zero new integrated builds. [Original transfer](../heldout-transfer/README.md) · [Post-transfer receipt](../heldout-transfer/development/h264-serial-replay.json)

## PACE and reproduction

The hardware driver ran on one pinned CPU in existing ICE allocation 7243955 on `ice-bw-cpu`, account `ece`, QOS `coe-ice`. The allocation provided 12 CPUs, 60 GB and zero GPUs. It queued for 11 seconds and the measurement reused it with zero additional allocation wait. The driver took **417.50 seconds elapsed** and **409.13 stage worker CPU seconds**, including 266.03 seconds of route wall time. It used node-local scratch and wrote completed stages to shared storage. The launch used a 30-minute Slurm step with a 1,740-second driver deadline and a 240-second per-stage limit. A separate matched PACE throughput trial measured 51.239 s versus 27.040 s for eight identical firmware simulations using one versus two workers. [Environment and tool hashes](preflight.json) · [Matched simulator throughput](../optimized-transfer/throughput.md)

For the same stock CPU and ten seeds, the earlier PACE SHA workflow spent 214.36 seconds routing, versus 131.55 seconds here. All ten stock Fmax values agree exactly. The mapped netlists agree byte for byte after normalizing the CAD installation path. The earlier timer included Make and scratch-local logging, while this driver timed nextpnr directly and wrote reports to the shared workspace. The 1.63× ratio describes those two observed workflow runs. The 1.895× simulator trial above isolates worker concurrency. [Earlier stock stage times](../measurement/measurement.json) · [Current original driver receipt in archive](raw-evidence.tar.xz)

The authorized substitute hardware archive was `668c368f`. The selector and firmware checkpoint was `361e4485`, and the hardware protocol and driver checkpoint was `7bb0f6c7`. The raw receipt's `source_commit` of `39c4e3dc` identifies the pinned source of the original hardware fixture. The bundle includes its source digests, full mapped cores, stage logs, reports for all 20 routes and authenticated simulator executables. Its original receipt SHA-256 is `7a303f883d8921ebfde22b00432a51e821646d62a4a8e95ecb10986049cd0b14`. [Raw evidence archive](raw-evidence.tar.xz) · [Prerequisites for native reproduction](../narrow-multiply/matmult-transfer.md)

From the repository root, use Python 3.11 and the project's test environment. The offline replay checks the archive, recomputes scores from raw evidence, regenerates the typed ELF proof, supplies the verified stock baseline, and feeds the authenticated measurement back to the normal selector. It runs without CAD tools.

```bash
bundle=results/cpu-node-pace/shared-serial-measurement
work=$(mktemp -d)
bash "$bundle/replay.sh" "$work/replay"
for name in validation evaluation paths request history decision; do
    cmp "$bundle/$name.json" "$work/replay/$name.json"
done
python -m pytest -q tests/test_edn_serial_driver.py tests/test_verify_edn_serial.py \
  tests/test_shared_serial.py tests/test_signed16_selection.py
```

The focused suite passed 85 tests. To reproduce the development-only isolated carry check, set `cad` to the pinned OSS CAD suite and `cpu` to one allocated CPU. The command emits the tested RTL and the machine-readable proof and mapping result. [Test output](tests.txt)

```bash
taskset -c "$cpu" python scripts/pace-research/serial_mul16_carry.py --cad "$cad" \
  --routes "$work/replay/raw" --emit "$work/hard-carry.v" > "$work/hard-carry.json"
```
