# Nettle-AES early-capture verification

Early input capture reuses the archived mask, shift and add singleton in four additional executed Nettle-AES sites. Both firmware versions passed the benchmark verifier under Spike. The trace checker reconstructed all 256 ciphertext bytes and all 256 decrypted bytes and compared them with the bundled expected ciphertext and plaintext.

| Firmware | Timed custom executions | Timed retirements |
|---|---:|---:|
| Original placement | 146,016 | 3,791,328 |
| Early input capture | 210,912 | 3,661,536 |
| Change | +64,896 | −129,792 |

The checker matched every linked custom PC to its original three stock instructions and checked the timed execution count for each site. It checked 147,888 original and 213,616 early-capture results, including warm-up, against the register values immediately before the instruction. [Firmware and trace receipt](aes-early-capture.json)

The archive measures the original placement on PicoRV32 at **+76 LUT4**, **61.98 MHz** median and **17,751,800 cycles**. The early-capture result measures retirement and architectural effects in Spike. Integrated cycles for the new firmware remain open. [Archived hardware](../../../hw/engine/results/builds/235506ca168e.json)

## Reproduce on the PACE CPU

Use the Nettle-AES output directory from the retained-stock transfer replay as `stock`. It contains the original assembly, Pico startup object, flat binary, ROI PCs and stock receipt. Set `work` to an empty job-local directory, `cross` to the pinned xPack bin directory, `spike_build` to the pinned Spike build, `spike_src` to its source, `dtc_bin` to the device-tree compiler bin directory, and `py` to the absolute project Python path. [Toolchain pins](../setup/tools.json) · [Spike provisioning](../stock-shifts/README.md)

```sh
set -eu
module load gcc/12.3.0 boost/1.82.0-atomic python/3.11.9
research=scripts/pace-research
mkdir "$work/raw"
taskset -c "$cpu" timeout 60 g++ -std=c++20 -O2 -shared -fPIC \
  -iquote "$spike_build" -iquote "$spike_src/riscv" -iquote "$spike_src/softfloat" \
  -iquote "$spike_src/disasm" "$research/aes_capture_spike.cc" -o "$work/ext.so"
env -i PATH="$cross:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" "$py" "$research/aes_capture_firmware.py" \
  --work "$work/raw" --stock "$stock" --cross "$cross" \
  --spike "$spike_build/spike" --extension "$work/ext.so" > "$work/aes-early-capture.json"
cmp "$work/aes-early-capture.json" results/cpu-node-pace/early-capture/aes-early-capture.json
```

The verification command took 45.26 seconds elapsed and 44.88 user-plus-system CPU seconds on one PACE CPU, excluding compilation of the Spike extension. An initial checker run looked for retirement reads at the addresses of the saved counter variables. The verification above checks the read instructions at the start and stop trigger functions.
