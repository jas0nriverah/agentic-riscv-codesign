# Measure the EDN serial core on blocked Matmult

The same signed-16 PCPI unit can run the EDN development workload and the blocked two-column Matmult workload. Matmult uses the verified **22,545,062-cycle** blocked software as its stock control. Preflight authenticated the blocked Pico flat image and the marker addresses from its linked ELF, then reconstructed the patched flat image. The two instruction words agree with the Spike receipt, which records identical ordered effects and all 46 timed output matrices. The PACE preflight also verified the current CPU allocation and all 11 pinned toolchain files, including the synthesis and routing executables. It spent zero builds. [Preflight receipt](matmult-transfer-preflight.json) · [Frozen transfer input](matmult-transfer-spec.json) · [Matmult functional evidence](../software/matmult-serial-spike.json)

With `--matmult-blocked`, the measurement driver builds one stock simulator and one candidate simulator. It runs both stock images on both simulators and each patched image on the candidate. A program must pass benchmark verification, retain its expected retirement count and reproduce the stock control on the candidate before its timing result is eligible. Both programs share two integrated mappings and **20 routes total**, one stock and one candidate route for each seed 1–10 at 12 MHz. Each program uses its own measured cycle ratio, the same stock and candidate median clock ratio clamped at one, and the same **+250 integrated LUT4** cap. The receipt records a separate stock fallback for each program. An over-cap result or shared build or routing failure retains both fallbacks. If both programs fail verification, the driver records both failures and stops before mapping that core. [Measurement driver](../../../scripts/pace-research/measure_edn_serial.py)

The original EDN timing score uses the unchanged **34,823,302-cycle** development input. The offline verifier compares that candidate against the **32,912,956-cycle** FIR-unrolled software separately. An EDN hardware recommendation must beat that faster software after clock adjustment. The explicit FIR opt-in adds a directly matched comparison on the unrolled input. It checks both retained ELF and Pico flat images, the marker addresses in both ELFs, and all 19 proved signed-16 replacements before any build. FIR uses the same two cores, 20 routes, and 1,740-second total deadline. Its measured comparison and fallback have their own `edn-fir-unrolled` record. [EDN FIR control](../software/edn-fir-unroll.md) · [Functional verification](../software/edn-fir-serial-spike.md) · [Pinned shared preflight](shared-fir-preflight.json)

## Reproduce

Use the retained `blocked/pico.bin` produced by the blocked Matmult recipe. The hardware preflight below checks the tools and current allocation before a measurement. With no optional workload flags the driver runs the archived EDN-only protocol. The offline verifier also accepts the additional workload evidence. [Matmult software recipe](../software/matmult-two-column.md) · [PACE setup](README.md)

```bash
taskset -c "$cpu" "$py" scripts/pace-research/measure_edn_serial.py preflight \
  --cad "$cad" --matmult-blocked "$blocked/pico.bin"

taskset -c "$cpu" "$py" scripts/pace-research/measure_edn_serial.py measure \
  --cad "$cad" --output "$evidence" --matmult-blocked "$blocked/pico.bin" \
  --retain-simulators

"$py" scripts/pace-research/verify_edn_serial.py "$evidence"
```

Use a new evidence directory for each measurement. The offline verifier audits the raw simulator logs, firmware hashes, both integrated mappings and all 20 route reports. It recomputes each workload’s decision, preserves the stock fallback for a failed workload, and reports the frozen EDN candidate’s timing-adjusted comparison against FIR-unrolled software separately. [Offline verifier](../../../scripts/pace-research/verify_edn_serial.py)

The optional `--retain-simulators` flag keeps `simulators/stock-Vcore_top` and `simulators/candidate-Vcore_top` under the evidence directory after a complete or over-cap measurement. The receipt records each file’s size and SHA-256. The offline verifier checks both artifacts against the simulator digests already bound to the measurement before reporting their paths. Keep the evidence directory on durable storage to replay later firmware on the same simulator executables with a compatible runtime. Legacy receipts still verify with their original evidence.

Add these flags to either driver command to include FIR-unrolled EDN. Set `unrolled` and `fir_serial` to the retained stock and serial Spike replay directories and `cross` to the pinned xPack bin directory. The FIR flags also work with the original EDN comparison alone. [Retained FIR inputs](../software/edn-fir-serial-spike.md)

```text
--edn-fir-stock "$unrolled" --edn-fir-serial "$fir_serial" \
--fir-readelf "$cross/riscv-none-elf-readelf"
```

## Four-column Matmult

The verified four-column stock firmware takes **21,012,342 cycles**. Its four certified replacements project **14,020,342 cycles**, requiring more than **66.7243%** of stock clock to beat that software. Pairing it with the projected FIR-unrolled candidate raises the joint requirement to **68.4647%**. Running the older two-column patch against the same four-column software control requires **74.0187%**. The shared evaluation reports each matched score and its separate comparison against the fastest verified software, with the candidate's cycles converted to stock-clock cycles using the clamped routed ratio. [Functional replay](../software/matmult-four-column-serial.md) · [Shared admission and clock thresholds](shared-decision.json)

Pass the four-column stock image to the same driver alongside any of the existing workload flags. It authenticates the linked private-kernel proof, software and Spike receipts, stock image, four exact replacements, retirement window and output-matrix digest. The driver reconstructs the verified patched image. This adds three firmware runs on the same stock and candidate simulators. The physical protocol still charges one candidate, maps the same two cores and routes 20 times. An allocation-pinned preflight with all four firmware variants and all eleven tool hashes completed with zero builds. [Stock image](../software/matmult-four-column.pico.bin.xz) · [Pinned preflight](shared-four-column-preflight.json)

```bash
four=$(mktemp)
xz -dc results/cpu-node-pace/software/matmult-four-column.pico.bin.xz > "$four"
taskset -c "$cpu" "$py" scripts/pace-research/measure_edn_serial.py preflight \
  --cad "$cad" --matmult-four-column "$four" --matmult-blocked "$blocked/pico.bin" \
  --edn-fir-stock "$unrolled" --edn-fir-serial "$fir_serial" \
  --fir-readelf "$cross/riscv-none-elf-readelf"
```

A completed measurement containing the new workload exposes it in the offline verifier and shared evaluation as `matmult-four-column`. The same flag on the shared evaluation enables replay with an authenticated retained simulator pair when the original measurement lacks this workload.

## Run the exact candidate selected by the stock width proof

The typed four-column firmware loads the operands through signed halfword loads. The generic proof selects four sites covering 368,000 timed products. This stock firmware matches the untyped four-column control at 21,012,342 cycles. The typed candidate’s flat-image SHA-256 begins with `3dd71787`. The untyped candidate’s digest begins with `ee5df8ab`. The rank history checks the stock image, candidate image, implementation and timed trace for each request. [Typed functional validation](../software/matmult-four-column-typed.md) · [Typed production requests](typed-matmult-decisions.json)

Decompress the typed stock image and pass it to either driver mode. The option works alone or alongside the flags above. With both four-column images supplied, the verifier scores each firmware separately, and the shared evaluator uses FIR-unrolled EDN and typed four-column Matmult for its matched joint result. A five-workload preflight reconstructed the typed candidate, verified all linked receipt hashes, and checked 11 tools on the allocated CPU. [Retained typed stock image](../software/matmult-four-column-typed.pico.bin.xz) · [Five-workload preflight](shared-typed-preflight.json)

```bash
typed=$(mktemp)
xz -dc results/cpu-node-pace/software/matmult-four-column-typed.pico.bin.xz > "$typed"
taskset -c "$cpu" "$py" scripts/pace-research/measure_edn_serial.py preflight \
  --cad "$cad" --matmult-four-column-typed "$typed" \
  --edn-fir-stock "$unrolled" --edn-fir-serial "$fir_serial" \
  --fir-readelf "$cross/riscv-none-elf-readelf"
```

After a completed physical campaign, use `--workload matmult-four-column-typed` when importing the verified shared result into the pending typed rank request. The importer checks the trusted measurement receipt and exact firmware identities before producing the attempt history consumed by `rank-next --attempts`. The end-to-end regression uses real firmware and proofs with simulated stage results to exercise this path. [History importer](../../../scripts/pace-research/shared_serial_rank_attempt.py) · [Measurement and ranking regression](../../../tests/test_verify_edn_serial.py)
