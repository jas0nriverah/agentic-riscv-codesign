# Spike verification of serial signed-16 multiplication on FIR-unrolled EDN

The FIR-unrolled EDN firmware can use the same signed-16 multiply instruction previously verified on the earlier EDN binary. The replay recompiles the unrolled software with pinned tools, checks the complete deterministic ELF and flat image against the measured software receipt, and reruns the width proof on the authenticated ordered stock PC trace. It replaces the 19 certified instruction words while preserving register fields, addresses, and every other byte in the ELF and Pico flat image. [Unrolled firmware and width proof](edn-fir-unroll.json) · [Original EDN opcode and functional model](edn-narrow-execution.json)

The pinned EDN extension in Spike matches the archived unrolled stock execution across all 2,985,000 logged commits. The replay checks the ordered PCs, architectural effects, retirement markers, and multiply operands and results. A separate FIR audit matches all 217,500 timed products and recomputes each of the 4,350 output stores from its 50 products. The patched program exits successfully after 546,273 timed custom instructions and retains 2,945,009 timed retirements. [Functional receipt](edn-fir-serial-spike.json)

The unrolled stock firmware measured **32,912,956 cycles**. The serial combination projects **22,533,769 cycles**, or **1.4606×** at stock frequency, under the existing 21-cycle service model. It would need to retain more than 68.47% of stock frequency to improve on unrolled stock software. This replay establishes functional equivalence in Spike. The combined implementation’s PicoRV32 cycles, integrated LUT4 cost, and routed clock remain unmeasured. [Software measurements and timing model](edn-fir-unroll.md)

The replay took 57.48 seconds elapsed and 57.10 worker CPU seconds on one allocated CPU. The FIR trace, width proof, and narrow execution regression suites passed 30 tests and two subtests.

## Reproduce

Use the `unrolled` subdirectory from the [stock software replay](edn-fir-unroll.md#reproduce-on-one-cpu), the pinned Embench source and xPack compiler, and the original EDN Spike extension identified in the [functional receipt](edn-narrow-execution.json). Provide Spike’s runtime dependencies and device-tree compiler as in the stock software replay. The command emits the patched Spike ELF and Pico flat image in an empty work directory. [Replay script](../../../scripts/pace-research/edn_fir_serial_spike.py)

```sh
serial=$(mktemp -d)
PYTHONPATH=. PATH="$dtc_bin:$PATH" taskset -c "$cpu" python scripts/pace-research/edn_fir_serial_spike.py \
  --unrolled "$unrolled" --work "$serial" --embench "$embench" --cross "$cross" \
  --spike "$spike" --extension "$edn_extension" \
  | cmp - results/cpu-node-pace/software/edn-fir-serial-spike.json
```
