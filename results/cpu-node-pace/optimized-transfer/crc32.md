# Optimized CRC32 on previously routed PicoRV32 cores

The cycle-first singleton saved **6,092,800 cycles** on the frozen optimized CRC32 firmware and scored **1.5945×** versus optimized stock using the repository's archived-clock convention. The frequency singleton saved **1,218,560 cycles** and scored **1.0833×**. Both choices fit the +750 LUT4 allowance. The frequency choice removed 348,160 retired instructions. The cycle-first choice preserved the retirement count and replaced a sequential multiply with a five-cycle custom instruction. [Frozen choices](../software/crc32-joint-hardware-spec.json) · [Transfer protocol](protocol.json) · [Measurement receipt](crc32.json)

| Firmware and core | Window cycles | Retired instructions | Integrated LUT4 | Ten-seed median from published MHz | Cycle-only speedup vs. optimized stock | Archived-clock score vs. optimized stock |
|---|---:|---:|---:|---:|---:|---:|
| Optimized stock | 15,852,102 | 2,266,125 | 2,439 | 61.485 | 1.0000× | 1.0000× |
| Frequency `235506ca168e` | 14,633,542 | 1,917,965 | 2,515 (+76) | 61.975 | 1.0833× | 1.0833× |
| Cycle-first `8157fa297620` | 9,759,302 | 2,266,125 | 3,063 (+624) | 60.350 | 1.6243× | 1.5945× |

The archived-clock column uses stock's published 61.48 MHz median and caps the candidate/stock clock ratio at 1.0. Using the median of the ten published stock samples directly gives 1.5943× for the cycle-first choice. Both treatments give 1.0833× for the frequency choice. Relative to the original stock firmware's 22,461,391 cycles, optimized stock is 1.4169× faster by cycle count. The frequency and cycle-first choices reach 1.5349× and 2.2591×, respectively, using the calculated seed medians and the same capped clock ratio. The ten archived seeds have 0.01 MHz publication precision. [Stock area and rounded median](../../../hw/results/baseline.csv) · [Stock seed table](../../../hw/dryrun/critical_paths.csv) · [Frequency route receipt](../../../hw/engine/results/builds/235506ca168e.json) · [Cycle-first route receipt](../../../hw/engine/results/builds/8157fa297620.json)

The run used one PACE CPU in allocation 7241215 and reconstructed each simulator once. Each candidate used the hardware sources from the revision that introduced its physical receipt. The frequency receipt's source-program label changed from `nettle-aes` to `crc32` in a later sweep. Generating the singleton with either metadata value produced byte-identical RTL. The stock simulator used the revision that published the ten stock seed clocks. The published archive provides seed timings and integrated LUT counts, with raw route reports, netlist hashes and original tool binary hashes unavailable. The fresh CRC32 hardware pilot remains unmeasured. This replay used zero new FPGA maps, routes or physical requests. [Measurement receipt](crc32.json)

Before loading optimized firmware, both reconstructed candidates matched the original stock window at **22,461,391 cycles** and **3,831,152 retirements**. The original fused windows matched at **21,242,831 cycles** on the frequency core and **15,324,111 cycles** on the cycle-first core, each with **3,482,992 retirements**. The rebuilt original stock and original cycle-first fused images matched their published flat-image hashes. The original frequency image was rebuilt with the archived rewriter and matched both historical site decisions, all marked PCs, and the original fused counters. All 32 archived microtest outcomes matched, including the five-cycle custom instruction timing for both candidates. The optimized stock image produced identical counters on all three simulators. Each optimized image was checked against its frozen flat-image SHA, ELF SHA and retirement marker addresses. All benchmark verifier runs exited with `tohost=1`. [Original stock binding](../early-capture/transfer/crc32.json) · [Original cycle-first image binding](../open-inventory/crc32-binding.json) · [Frozen ELF and marker identities](../software/crc32-sim-symbols.json) · [Frequency checksum evidence](../software/crc32-frequency-execution.json) · [Invariant-multiply proof](../software/crc32-invariant-multiply.json)

## Reproduce the simulator replay

Use the pinned PACE tools and the three firmware pairs at the paths in the joint hardware specification and ELF receipt. Set `tools` to the directory containing the extracted OSS CAD Suite, xPack, and Embench plus the pinned Embench tarball. Set `work` to an empty node-local scratch directory. [Tool pins](../setup/tools.json) · [Firmware reproduction](../software/crc32-joint.md) · [Multiply firmware](../software/crc32-invariant-multiply.md)

```bash
taskset -c 4 timeout 900 python3 scripts/pace-research/measure_crc32_archival_transfer.py \
  --tools "$tools" --work "$work" --output "$work/crc32-transfer.json"
```

The recorded run continued from the three simulator builds using `--prepared`. The executables and their build logs were copied to `generated/pace-tools/optimized-transfer/crc32/` and verified against the measurement receipt. [Replay script](../../../scripts/pace-research/measure_crc32_archival_transfer.py)
