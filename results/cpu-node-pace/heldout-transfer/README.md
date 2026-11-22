# H.264 whole-invocation transfer

The [frozen protocol](protocol.json) uses the retained V8 TACLeBench `sequential/h264_dec` `-O2` ELF and original input. The window begins at `h264_dec_main` entry and includes all called helpers through the return to the wrapper. The caller, initialization, return check, and output capture are outside the window. The [stock qualification](h264-stock.json) matches each executed instruction word to the ELF, verifies the control-flow edges and returns, and reconciles the expected output and passing self-check. The window has 21,133 retired instructions, including 1,208 scalar `mul` executions across 16 PCs.

Both generic multiply finders abstained when the whole-image control-flow verifier encountered `fence rw,rw` at `0x80000284`, outside the timed window. The empty site lists therefore describe a proof failure. The ordinary finder ran on that same window.

| Ordinary singleton evidence | Result |
| --- | --- |
| Distinct formulas, size two through five | 58 |
| Exact-formula V8 input feature receipts | 50 |
| Exact-formula matches among 65 verified archived routed singletons | 6 |
| Matched archived area deltas | +41 to +82 LUT4 |
| Largest modeled cycle saving ceiling over the invocation | 47,616, from finder rank 2 |
| Largest ceiling among the six routed matches | 2,304 |
| Ceiling for the first formula in the raw finder order | 13,312 |

The rank-2 formula is `sub(srai(add(mulh(in0,in1),in0),5),srai(in0,31))`. It has no exact-formula match in the routed archive. The ceilings use the sequential multiplier and two-stage shifter cost model, assume a five-cycle replacement at every finder occurrence, and allow overlap in the sum. They apply conditionally to that model and verified replacements.

The unchanged sequential PicoRV32 model with zero-wait RAM took 203,300 cycles from kernel entry launch to caller continuation launch. The stock observation matches all 21,133 ordered PC and instruction-word pairs and the original output. A startup-only replacement of the `mtvec` write with a NOP allowed the firmware to run on this core. The measured denominator gives a conditional stock-clock ceiling of 1.3059× for the largest modeled saving and 1.0115× for the largest saving among routed matches, using `C / (C - U)`. [Stock timing receipt](h264-stock-picorv32-timing.json)

The linked ELF establishes structural occurrences. The retained archive lacks verified H.264 executable placement, leaving the placement-aware frequency and cycle-first requests unresolved. The feature matches identify archived inputs for isolated area modeling. The six routed matches transfer historical area and clock metadata by formula identity. H.264 candidate cycles and usable frequency-adjusted speedups remain unknown. [Ordinary receipt](h264-ordinary.json)

## Reproduce the trace and ordinary assay

From the repository root, use the frozen allocation's CPU affinities and the RISC-V disassembler with SHA-256 `b67ab572f7c3806067447dfaca085407b53e7ac51cabed4ba9b7127c1b6d8944` (xPack GNU RISC-V Embedded GCC 15.2.0-1). Set `RISCV_OBJDUMP` to its executable path.

```sh
transfer_run=$(mktemp -d)
transfer_receipts=results/cpu-node-pace/heldout-transfer
timeout 300s taskset -c 4 python -B scripts/pace-research/h264_stock_qualification.py \
  --output "$transfer_run/stock.json" --elf "$transfer_run/stock.elf" \
  --timed-pcs "$transfer_run/kernel.pcs"
timeout 300s taskset -c 5 python -B scripts/pace-research/h264_ordinary.py \
  --elf "$transfer_run/stock.elf" --trace "$transfer_run/kernel.pcs" \
  --stock-receipt "$transfer_receipts/h264-stock.json" --objdump "$RISCV_OBJDUMP" \
  --output "$transfer_run/ordinary.json"
cmp "$transfer_run/ordinary.json" "$transfer_receipts/h264-ordinary.json"
```

The qualification receipt includes the host and Slurm job ID. The ordinary replay uses the archived stock qualification receipt and independently verifies the regenerated ELF and timed-PC export against it.

The 124 KiB stock-model archive contains the generated headers, original executable and four compiled inputs used to authenticate the stock timing model. Load GCC 12.3.0 and point `VERILATOR_INCLUDE` at `share/verilator/include` in the pinned PACE CAD distribution. The timing receipt records the original paths, link arguments and input hashes.

```sh
mkdir "$transfer_run/model"
tar -xJf "$transfer_receipts/stock-model.tar.xz" -C "$transfer_run/model"
timeout 300s taskset -c 4 python -B scripts/pace-research/h264_stock_timing.py \
  --sim "$transfer_run/model" \
  --verilator-include "$VERILATOR_INCLUDE" \
  --output "$transfer_run/stock-timing.json"
```

## Later development check on a reused core

After closing the frozen transfer, a decoder diagnostic recognized canonical memory fences and proved three signed-16 sites with 132 executions. We fixed those sites and the check before running patched H.264 firmware on the shared serial core. Stock and serial hardware both ran the original firmware in 203,300 cycles. The patched image took **200,792 cycles** and reproduced the complete trace, every custom result and the original output. At +170 integrated LUT4, 62.915932 MHz stock and 45.503662 MHz serial, elapsed kernel time increased from **3.231 to 4.413 ms**. The candidate scored **0.7323×** and stock won at 1.0000×. H.264 spent zero additional physical builds. This diagnostic followed inspection of the original transfer result. [Separate frozen protocol](development/h264-serial-protocol.json) · [Development receipt](development/h264-serial-replay.json)

To replay with the matching compiler and Verilator headers, first run the shared serial offline replay and set `RAW` to its extracted raw evidence directory. Then run from the repository root on a CPU allocation with the recorded affinity available.

```bash
d=results/cpu-node-pace/heldout-transfer/development
models=$(mktemp -d)
tar -xJf "$d/observer-models.tar.xz" -C "$models"
timeout 90s taskset -c 4 python -B "$d/h264_serial_replay.py" --models "$models" \
  --include "$VERILATOR_INCLUDE" --hardware-receipt "$RAW/receipt.json" --output "$models/result.json"
```
