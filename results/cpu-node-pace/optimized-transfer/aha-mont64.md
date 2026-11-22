# AHA-Mont64 firmware transfer on the +49 LUT4 singleton

Early capture took **17,022,475 simulated window cycles**, exactly matching the projection. It saved 1,624,320 cycles over ordinary placement on the same singleton, a 1.0954× speedup. Relative to the faster stock fallback, the early-capture image achieved **1.4294× by cycles** and **1.3708× after applying the archived clocks**. Its archived-clock score against the original stock firmware was 1.4440×. [Replay receipt](aha-mont64.json)

| Firmware | Simulated window cycles | Retirements | Archived-clock score vs. optimized stock |
|---|---:|---:|---:|
| Original stock, archive control | 25,631,371 | 4,475,851 | |
| Original fused, archive control | 21,949,579 | 4,042,699 | |
| Optimized stock fallback | 24,331,915 | 4,475,851 | 1.0000× |
| Unoptimized software with ADD and OR bound to one slot | 19,188,235 | 3,717,835 | 1.2161× |
| Optimized software with ordinary placement | 18,646,795 | 3,717,835 | 1.2514× |
| Optimized software with early capture | 17,022,475 | 3,501,259 | 1.3708× |

The replay used the PicoRV32 wrapper and zero-wait memory harness from the archive revision that introduced `ec5462b8cfca`. The single PCPI slot implements `add(srli(in0,31),slli(in1,1))` in five cycles. The wrapper enables the sequential multiply and divide units and uses iterative shifts. The regenerated engine matches the earlier formal proof's RTL hash. The replay used Verilator on CPU5 in allocation 7241215 and performed zero FPGA mappings or routes. [Archived core](../../../hw/engine/results/builds/ec5462b8cfca.json) · [Engine proof](../semantic-reuse/aha-engine-proof.json) · [Frozen protocol](protocol.json)

The original firmware replay checks both the stock and fused cycle and retirement counts. The archive has no original fused flat-image hash. The script reconstructs that binary from pinned original compiler output using the archived rewriter, compares all 14 archive site decisions and their linked stock PCs, and checks the reconstructed fused firmware on Spike. For the subsequent firmware variants it authenticates each retained Spike log and its paired executable image. The Pico and Spike images differ only at the startup instruction that sets Spike's machine state. All cycles refer to the interval between the two retirement-marker stores, and `tohost=1` means the benchmark verifier passed. [Replay receipt](aha-mont64.json) · [Original binding receipt](../semantic-reuse/aha-firmware.json) · [Optimized binding receipt](../semantic-reuse/aha-software.json) · [Early-capture receipt](../early-capture/aha-optimized.json)

The score uses the archived 58.96 MHz candidate and 61.48 MHz stock medians. The clocks are published to two decimal places. The historical design used 2,488 LUT4 versus stock's 2,439, so the +49 delta fits the +100 cap. The optimized stock fallback is 1.0534× faster than the original stock firmware and costs zero additional LUT4. [Stock area and frequency](../../../hw/results/baseline.csv) · [Candidate area and seed receipts](../../../hw/engine/results/builds/ec5462b8cfca.json)

## Reproduce the simulator replay

Use the pinned tools from the earlier AHA study. Set `reference` to that study's retained `raw` directory, `control` to its optimized control directory, and `early` to the output directory of the early-capture replay. The original binding study also produces `extension`. Use an empty scratch directory for `work` and the pinned Spike build for `spike_build`. [Tool pins](../setup/tools.json) · [Original and optimized firmware commands](../semantic-reuse/README.md) · [Early-capture firmware command](../early-capture/README.md)

```bash
module load gcc/12.3.0 boost/1.82.0-atomic python/3.11.9
taskset -c 5 timeout 850 python3 scripts/pace-research/measure_aha_transfer.py \
  --work "$work" --cad "$cad" --cross "$cross" --embench "$embench" \
  --reference "$reference" --control "$control" --early "$early" \
  --spike "$spike_build/spike" --extension "$extension" --dtc "$dtc_bin" \
  --output "$work/aha-mont64.json"
```

The receipt includes scratch paths, simulator executable hashes, timestamps and wall durations from the individual run. Compare the firmware and RTL hashes, counters, and scores when reproducing it. [Replay script](../../../scripts/pace-research/measure_aha_transfer.py)

On the same workspace, the receipt's `retained_artifacts` records the byte sizes and hashes of the two exact simulators, both build logs and six firmware images in `generated/pace-tools/optimized-transfer/aha-mont64`. For a warm replay, verify the desired image and simulator hashes, then invoke `taskset -c 5` with the retained simulator, flat image, the three recorded addresses in the order `tohost instret_start instret_stop`, and the limit `100000000`. Supply the addresses in hexadecimal. This uses the existing executable directly. [Runtime inputs](aha-mont64.json)
