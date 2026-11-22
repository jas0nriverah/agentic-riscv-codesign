# Four-column matmult-int signed-16 transfer

The four-column kernel has four private MUL sites eligible for the same EDN signed-16 serial instruction. A same-layout firmware patch changes the four instruction words in the Spike ELF and in the two flat image flavors. The stock PicoRV32 software control measured **21,012,342 window cycles**. The service-cycle model projects **14,020,342 cycles** for the replacement, using 368,000 replacements at 21 cycles each in place of 40-cycle stock MULs. This is a projected 1.4987× speedup at stock frequency, with a candidate clock ratio of 66.72% needed to tie the software control. [Stock measurement](matmult-four-column.json) · [Serial service-cycle model](../narrow-multiply/headroom.json)

## Linked operand proof

The pinned `main` invokes `initialise_benchmark` before warmup and the timed window. Starting at zero, the recurrence `(133 * Seed + 81) % 8095` stays in `[0, 8094]` and populates both reference matrices. The private kernel's sole call at `0x80000418` follows two 1,600-byte copies. Its RV32 ABI parameters `a0`, `a1` and `a2` hold the base of `ArrayA`, `ArrayB` and `ResultArray`, respectively. The linked five 1,600-byte matrix spans are disjoint.

The kernel uses one A word at `A + 80*row + 4*index` and four B words at `B + 80*index + 4*(col+lane)`. The compiler implements those indices with a four-byte A increment, an 80-byte B increment, and a 16-byte column block increment. The four loaded B registers reach the MUL at the corresponding site without an intervening overwrite. The four site PCs in lane order are `0x800002e8`, `0x800002cc`, `0x800002d8`, and `0x800002e0`. Their inputs all fit signed 16 bits. The serial unit returns the same signed product as the stock low-word multiply, and all cumulative sums fit signed 32 bits. The patch is bound to the source hash, linked private symbol range, matrix spans, call word and exact four instruction words. It preserves the public multiply body and reference-matrix initialization. [Frozen memory-domain proof](matmult-four-column-serial.protocol.json)

## Functional check

The existing EDN extension ran the patched program in Spike. A whole-stream comparison checks all 2,100,000 commits against the authenticated stock trace, including ordered privileges, PCs, and register and memory effects, with the four authenticated encoding differences. The checked commits independently reproduce the stock timed matrix audit, including all 368,000 products, both 400-word input copies for each repetition, and all 18,400 output words across 46 repetitions. Each site executed 92,000 times in the timed window and 2,000 times during warmup. All 376,000 replacements received signed-16 operand pairs and matched full RV32 products. The verifier exited successfully at the same 2,029,428 timed retirements. The replay took 44.98 seconds elapsed and 44.81 CPU seconds on CPU5 of allocation 7241215. [Replay runner](../../../scripts/pace-research/matmult_four_column_serial.py) · [Functional receipt](matmult-four-column-serial.json)

## Physical measurement

A future matched measurement can share the EDN stock and serial hardware implementations and routing seeds. The frozen two-column transfer input identifies different firmware bytes and marker addresses. The four-column transfer needs its own authenticated stock and patched images and matched candidate cycles against the 21,012,342-cycle stock control. Candidate PicoRV32 cycles, integrated area, and routed frequency for the serial transfer remain unmeasured. This replay used zero candidate core simulations and zero physical builds. [Existing two-column physical specification](../narrow-multiply/matmult-transfer-spec.json) · [Shared measurement procedure](../narrow-multiply/matmult-transfer.md)

## Reproduction

Use the archived four-column run directory with `spike.elf`, both flat images, `matmult-int.c`, and `spike.log`. Set `columns_four` to that directory, `cross_bin` to the pinned cross tools, and `edn_extension` to the retained EDN extension. Use the same Spike module and `dtc` environment as for the software replay. The initial invocation stopped before simulation when the symbol reader returned function starts without symbol sizes. The completed runner reads sizes from the pinned `nm` as well.

```bash
work=$(mktemp -d)
PYTHONPATH=. taskset -c 5 timeout --kill-after=5s 480s \
  python3 scripts/pace-research/matmult_four_column_serial.py \
  --work "$work" --columns-four "$columns_four" --cross "$cross_bin" \
  --spike "$spike" --extension "$edn_extension" > "$work.json" 2> "$work.log"
```
