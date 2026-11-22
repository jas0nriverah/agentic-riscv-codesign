# Four-column blocking for matmult-int

Four-column blocking reduced the stock PicoRV32 window from **22,545,062 to 21,012,342 cycles**, a **6.80% reduction** and **1.07294× speedup**. It adds 128 bytes to the flat image. The frozen rule selects four columns as the software comparison and retains the committed two-column image as the fallback. [Measurement receipt](matmult-four-column.json) · [Predeclared protocol](matmult-four-column.protocol.json)

| Measurement | Two columns | Four columns |
|---|---:|---:|
| Window cycles | 22,545,062 | 21,012,342 |
| Whole-program cycles | 23,218,339 | 21,652,299 |
| Window retirements from counter markers | 2,418,036 | 2,029,428 |
| Timed word loads | 588,947 | 497,223 |
| Timed conditional branches | 203,367 | 106,767 |
| Timed low-word multiplies | 368,000 | 368,000 |
| Flat image bytes | 3,592 | 3,720 |

The four-column assembly uses one A load, four B loads and one loop branch per index. It keeps all four accumulators in registers throughout the inner loop. The paired rebuild, replay and audit took **54.15 seconds elapsed** and **53.88 CPU seconds** on CPU5 of PACE allocation 7241215. The experiment used one native worker and zero new hardware builds. [Allocation receipt](../allocation.json)

## Correctness

The four-column private kernel keeps four accumulators and shares each load from A across four adjacent columns. Both kernels operate on three disjoint 20×20 matrices, and 20 is divisible by both block widths. Each output accumulates the same 20 products in the original index order. The generator bounds each operand to `[0, 8094]`. The largest possible 20-term sum, `20 × 8094² = 1,310,256,720`, fits in signed RV32. The source rewrite preserves the two input copies and the public alias-capable functions. [Two-column baseline](matmult-two-column.md) · [Predeclared protocol](matmult-four-column.protocol.json)

The rebuilt two-column flat image, observer result and ordered timed PC digest matched the archive. For each variant, the Pico and Spike flat images differed at the startup trap-vector instruction. Both engines passed the benchmark verifier, and their timed retired PCs and retirement counts matched. The Spike audit checked 368,000 timed products by operand and result, both 400-word input copies per repetition, and each of the 18,400 final output words against an independent reference calculation. The two 46-matrix output streams had the same digest. [Replay runner](../../../scripts/pace-research/matmult_four_column.py) · [Measurement receipt](matmult-four-column.json)

## Reproduction

Run from the repository root on CPU5 of the retained allocation. Set the absolute paths for the pinned cross tools, Embench, stock observer and Spike. Include the retained `dtc` directory and Spike's library paths. The initial launch inherited host compiler search paths and stopped before either measurement. The clean environment below preserves the libraries needed by Spike and omits the host compiler search paths.

```bash
work=$(mktemp -d)
env -i SLURM_JOB_ID="$SLURM_JOB_ID" PYTHONPATH=. \
  LD_LIBRARY_PATH="$LD_LIBRARY_PATH" PATH="$cross_bin:$dtc_bin:/usr/bin:/bin" \
  taskset -c 5 timeout --kill-after=5s 480s "$(command -v python3)" \
  scripts/pace-research/matmult_four_column.py --work "$work" \
  --cross "$cross_bin" --embench "$embench" --observer "$stock_observer" \
  --spike "$spike" > "$work.json" 2> "$work.log"
```
