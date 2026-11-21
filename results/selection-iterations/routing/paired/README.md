# Timing the second qrduino build

**Stopping after simulation saved 138.28 elapsed seconds on this candidate (88.1%).** The staged path took 18.76 s. Evaluating the same candidate through all ten routes took 157.04 s. Both paths retained the existing 1.0239× instruction. This is a measured 8.37× ratio for evaluating the second candidate with a known incumbent on one PACE CPU. The cost of discovering that incumbent is outside the comparison. [Measurements and per-seed timings](measurement.json) · [Raw route and simulation outputs](measurement.tar.gz)

| Measurement | Staged | Exhaustive |
|---|---:|---:|
| Simulator build, stock and fused runs | 18.76 s including gate | 18.49 s |
| Integrated synthesis | skipped | 4.03 s |
| Ten routes | skipped | 134.53 s |
| Wall time, summed before rounding | **18.76 s** | **157.04 s** |
| Worker CPU time | 17.97 s | 154.73 s |

The stock program took 13,726,360 cycles. The fused program took 13,659,620. Its 1.004886× ceiling at the stock clock was below the incumbent before synthesis. Exhaustive measurement placed it at +55 LUT4 and 57.264 MHz, yielding **0.9146×** under the clamped timing convention. Its area, all ten individual clock measurements and its timing-adjusted speedup reproduced the published pilot. Both simulations verified program output. Routing accounted for 134.53 s of the 138.28 s saved. Every figure refers to PicoRV32 ENABLE_MUL=1, ENABLE_DIV=1, FAST_MUL=0. [Prior candidate receipt](../../../pace-cycle-selection/native/4fbc042947e4.json)

The measurement starts with a verified first build worth 1.0239× at the +250 integrated LUT4 cap. The second candidate is `andi(addi(in0,1),255)`. The two arms independently compile its simulator and run the same stock and fused program binaries on one CPU core. The staged arm calls the normal gate. The exhaustive arm calls the original engine targets for simulation, integrated synthesis and ten routes. [Frozen comparison](protocol.md)

## Reproduction

Use a CPU allocation, the pinned Embench and xPack distributions, and the **complete** 2026-10-19 OSS CAD Suite. The tool directory should contain `embench-iot-0466a18e4f6b47e19598d7c6ba72916d54b68f65`, `xpack-riscv-none-elf-gcc-15.2.0-1` and `oss-cad-suite`. The scripts check executable hashes against the original PACE pilot. The first preflight found that the previous stock-only tools directory contained Verilator but lacked Yosys. It exited before launching the exhaustive build. We extracted the full local distribution into fresh scratch and validated the pins. [Preflight failure](preflight-failure.json)

From the repository root, set `tools` to the tool directory and choose `cpu` from the CPUs assigned to the allocation. Use a fresh output directory. Each command runs a single native worker.

```bash
module load python/3.11.9 boost/1.82.0-atomic
work=$(mktemp -d)
timeout -k 5 360 taskset -c "$cpu" bash results/selection-iterations/routing/reproduce-native-stop.sh \
  "$tools" "$work/staged" "$work/staged.json"
timeout -k 3 1100 taskset -c "$cpu" python3 scripts/measure_qrduino_route_pair.py \
  --tools "$tools" --staged-scratch "$work/staged" --staged-receipt "$work/staged.json" \
  --scratch "$work/exhaustive" --output "$work/measurement.json"
python -m pytest -q tests/test_qrduino_route_pair.py tests/test_staged_routing.py
```

The staged duration is the wall time of the gate process. The exhaustive duration sums the simulator, mapper and ten individual seed-target invocations. Each charge includes make startup and the target's built prerequisites. Manifest preparation and validation of saved evidence are recorded or performed separately. The original pilot's stock baseline and the first candidate serve both arms. Their builds, preflight, tool installation, experiment setup and final report assembly fall outside the timed window. The archived seed clocks and original score provide an independent parity check. Both arms used CPU 87 in the running free ICE allocation with zero incremental queue time; staged ran first, so OS caches and node load were uncontrolled.
