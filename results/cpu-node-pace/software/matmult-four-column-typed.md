# Signed-16 operands in four-column matmult-int

The typed kernel matches the untyped four-column stock control at **21,012,342 timed cycles**, **2,029,428 timed retirements**, and **3,720 image bytes**. The generic signed-width proof certified all **four** timed MUL sites, covering **368,000 products**. The frozen rule selects the typed firmware as the software control. [Measurement and generic site evidence](matmult-four-column-typed.json) · [Untyped measurement](matmult-four-column.json)

The single source change casts the reused A value and each B value to `int16_t` inside the private four-column kernel. The matrices, accumulator type, two copies per repetition, and public ABI still use the original 32-bit `long`. Both operands are already in `[0, 8094]` at every private call. The conversions preserve each operand and the original signed arithmetic, with every 20-term sum bounded by 1,310,256,720. [Frozen typed protocol](matmult-four-column-typed.protocol.json) · [Linked private-domain proof](matmult-four-column-serial.protocol.json)

Pinned GCC compiled the five operand loads in the inner loop to `lh`. Each load still uses the address of its original 32-bit matrix element. The inner loop retains four MULs, while its operands now carry signed-width evidence in the linked instructions. The generic proof gets the linked Pico ELF, matching flat image, and ordered timed PC stream. [Source rewrite and replay runner](../../../scripts/pace-research/matmult_typed.py)

The site finder had no site list or matrix-specific assumptions. It used the linked `lh` producers to prove both operand widths at each MUL. The stock Pico and Spike runs passed the original verifier and agreed on ordered timed PCs and retirements. The independent Spike audit verified the products, both input copies per repetition and all 18,400 output words. The complete 46-matrix output digest matches the untyped run. The rebuild, stock replay and generic proof took 27.34 seconds elapsed and 27.22 CPU seconds on CPU5 of PACE allocation 7241215. [Measurement receipt](matmult-four-column-typed.json)

The generic certificate's patched Pico image hash matches the image independently reconstructed and checked in Spike with the retained EDN extension. All 2,100,000 ordered commits have the same PCs, privileges, and register and memory effects as the typed stock trace, with only the four certified instruction words differing. The independent audit matched all 368,000 timed products, 8,000 warmup products and 46 timed output matrices. The functional replay took 33.06 seconds elapsed and 32.91 CPU seconds on CPU5. Serial PicoRV32 window cycles remain unmeasured. [Functional receipt](matmult-four-column-typed-serial.json) · [Patched replay runner](../../../scripts/pace-research/matmult_typed_serial.py)

## Reproduction

Use the `matmult-int.c` emitted by the four-column software replay as `source`. Set the tool and repository paths as for the software replay. [Four-column software replay](matmult-four-column.md)

```bash
work=$(mktemp -d)
env -i SLURM_JOB_ID="$SLURM_JOB_ID" PYTHONPATH=. \
  LD_LIBRARY_PATH="$LD_LIBRARY_PATH" PATH="$cross_bin:$dtc_bin:/usr/bin:/bin" \
  taskset -c 5 timeout --kill-after=5s 480s "$(command -v python3)" \
  scripts/pace-research/matmult_typed.py --work "$work" --source "$source" \
  --cross "$cross_bin" --embench "$embench" --observer "$stock_observer" \
  --spike "$spike" > "$work.json" 2> "$work.log"
```

Use the resulting `$work/typed` directory as `typed` for the serial functional replay. Pass a fresh work directory and the retained EDN Spike extension.

```bash
serial_work=$(mktemp -d)
PYTHONPATH=. taskset -c 5 timeout --kill-after=5s 480s \
  python3 scripts/pace-research/matmult_typed_serial.py --work "$serial_work" \
  --typed "$work/typed" --cross "$cross_bin" --spike "$spike" \
  --extension "$edn_extension" > "$serial_work.json" 2> "$serial_work.log"
```
