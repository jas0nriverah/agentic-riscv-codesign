# Measure the EDN serial core on blocked Matmult

The same signed-16 PCPI unit can run the EDN development workload and the blocked two-column Matmult workload. Matmult uses the verified **22,545,062-cycle** blocked software as its stock control. Preflight authenticated the blocked Pico flat image and the marker addresses from its linked ELF, then reconstructed the patched flat image. The two instruction words agree with the Spike receipt, which records identical ordered effects and all 46 timed output matrices. The PACE preflight also verified the current CPU allocation and all 11 pinned toolchain files, including the synthesis and routing executables. It spent zero builds. [Preflight receipt](matmult-transfer-preflight.json) · [Frozen transfer input](matmult-transfer-spec.json) · [Matmult functional evidence](../software/matmult-serial-spike.json)

With `--matmult-blocked`, the measurement driver builds one stock simulator and one candidate simulator. It runs both stock images on both simulators and each patched image on the candidate. A program must pass benchmark verification, retain its expected retirement count and reproduce the stock control on the candidate before its timing result is eligible. Both programs share two integrated mappings and **20 routes total**, one stock and one candidate route for each seed 1–10 at 12 MHz. Each program uses its own measured cycle ratio, the same stock and candidate median clock ratio clamped at one, and the same **+250 integrated LUT4** cap. The receipt records a separate stock fallback for each program. An over-cap result or shared build or routing failure retains both fallbacks. If both programs fail verification, the driver records both failures and stops before mapping that core. [Measurement driver](../../../scripts/pace-research/measure_edn_serial.py)

The EDN timing score uses the unchanged **34,823,302-cycle** development input. Report that comparison separately from the available **32,912,956-cycle** FIR-unrolled software. An EDN hardware recommendation must beat that faster software after clock adjustment. The dual-workload run does not execute the FIR-unrolled input. [EDN FIR control](../software/edn-fir-unroll.md)

## Reproduce

Use the retained `blocked/pico.bin` produced by the blocked Matmult recipe. The hardware preflight below also accepts the pinned OSS CAD Suite root to check the tools and current allocation before a measurement. Omitting `--matmult-blocked` keeps the archived EDN-only workflow and its existing offline verifier. [Matmult software recipe](../software/matmult-two-column.md) · [PACE setup](README.md)

```bash
taskset -c "$cpu" "$py" scripts/pace-research/measure_edn_serial.py preflight \
  --cad "$cad" --matmult-blocked "$blocked/pico.bin"

taskset -c "$cpu" "$py" scripts/pace-research/measure_edn_serial.py measure \
  --cad "$cad" --output "$evidence" --matmult-blocked "$blocked/pico.bin"
```

Use a new evidence directory for a future measurement. The dual-program receipt records per-program runs and scores under `workloads` and shared maps and routes under `cores`.
