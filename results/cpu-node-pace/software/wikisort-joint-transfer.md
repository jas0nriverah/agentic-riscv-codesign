# WikiSort translation-unit transfer

Joining the unchanged `beebsc.c` and `libwikisort.c` files at the pinned `-O2` preserved the WikiSort workload and slightly reduced stock PicoRV32 cycles. The original link reproduced the archived executable and counters. Both binaries passed the benchmark verifier and agreed on all nine 400-record input and output arrays, all 3,600 testcase calls in order, all 19,793 comparison argument tuples in order, and all 2,000 reference LCG updates in both warmup and the measured window. [Transfer protocol](wikisort-joint-protocol.json) · [Machine-readable evidence](wikisort-joint-transfer.json)

| Stock firmware | Window cycles | Retired instructions |
|---|---:|---:|
| Original separate translation units | 6,916,129 | 1,182,160 |
| Joined translation unit | 6,902,527 | 1,180,959 |
| Separate translation units with the verified stack-pair deletion | 6,797,371 | 1,142,574 |

The join saved 13,602 cycles, or 0.197% of the original window. The separate stack-pair deletion remains 105,156 cycles faster than the joined build. The two edits were measured independently. [Stack-pair baseline](../../selection-iterations/software/wikisort-stock-rewrite.json)

The original firmware executes the LCG multiply in `rand_beebs` 2,000 times per window. The joined firmware executes one copy in each of five testcase callbacks 400 times. The benchmark loop still dispatches callbacks indirectly. Each callback rebuilds the constant with `lui` and `addi` immediately before its multiply, and none of the five multiply PCs lies on a local backedge. The joined image therefore exposes no LCG site for the CRC32 loop-invariant one-word replacement. No new hardware request was ranked for that rule. [CRC32 invariant comparison](crc32-invariant-multiply.md)

## Reproduce

Use the same xPack toolchain, Embench sources and pinned observer as the WikiSort stack-pair replay. Use the separate pinned Spike tool and host libraries from the CRC32 setup. Set `cross` and `dtc_bin` to the tools' bin directories and `cpu` to one allocated CPU. The scratch directory retains linked images and the complete stock and Spike traces. [WikiSort tool setup](wikisort-after-software.md) · [Spike tool setup](../retained-crc32.md)

```sh
scratch=$(mktemp -d)
env -i PATH="$cross:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout -k 3 150 /usr/bin/python3 -B \
  scripts/pace-research/wikisort_joint_transfer.py \
  --prefix "$cross/riscv-none-elf-" --embench "$embench" \
  --observer "$observer" --spike "$spike_build/spike" \
  --work "$scratch/work" --output "$scratch/result.json"
cmp "$scratch/result.json" results/cpu-node-pace/software/wikisort-joint-transfer.json
```
