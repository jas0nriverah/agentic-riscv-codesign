# The two WikiSort library edits also speed up Cubic

The same 16 stock RV32IM mask substitutions tested on WikiSort reduced Cubic from **45,093,132 to 43,959,272 cycles** on the retained PicoRV32. That gives **1.02579× at zero added LUT4**. Both programs link the same pinned GCC 15.2.0 double-precision multiply and divide members. The transfer used the same eight source pairs and mask initialization point in each member. Cubic had already been used to study legal hardware placements inside the multiply member. [Cubic measurements](mask-transfer.json) · [WikiSort software edits](../software/wikisort-divmask.md) · [Earlier Cubic hardware projection](source-rewrite.md)

| Cubic firmware | Measured timed cycles | Measured timed retirements | Measured cycles saved from stock | Custom model on the same sites |
|---|---:|---:|---:|---:|
| Stock | 45,093,132 | 6,605,928 | 0 | — |
| Multiply mask | 44,128,812 | 6,546,888 | 964,320 | 865,920 |
| Multiply and divide masks | 43,959,272 | 6,536,508 | 1,133,860 | 1,018,160 |

**Build decision.** Use the measured software baseline for these sites. The dedicated five-cycle low-halfword singleton projected 11 cycles saved per replacement versus the original two shifts. Software saved 98,400 more measured cycles than the hardware projection on the previously qualified eight multiply sites. Including division increases the difference to 115,700 across 16 sites. The original full-binary finder saw 57 low-halfword sites with 159,170 executions. The other 41 sites, covering 66,610 executions in six different library members, remain outside this experiment. Their value on the faster firmware would need a separate placement and timing check. [Stock formula and counts](cubic-local-candidates.json) · [Historical multiply-site projection and clock sensitivity](library-object-identity.json)

Every original labeled root matched the archived stock PC and execution count. Each multiply site executed 9,840 times and each division site 1,730 times. All three firmware images passed the benchmark output check on the stock CPU simulator and Spike. The checker compared all 92,560 ordered results by site, verified the AND encoding and committed result against the input registers at every edited site, and reconciled the complete retirement window between Spike and PicoRV32. The two instructions used to construct each mask executed once per hot-region entry, adding 23,140 retirements across both functions. Removing 92,560 shifts therefore reduced retirements by exactly 69,420. The serial run used one allocated CPU for 135.00 seconds elapsed, 130.56 seconds user and 2.09 seconds system. [Per-site hashes, counters and firmware hashes](mask-transfer.json) · [Transfer runner](../../../scripts/pace-research/cubic_mask_transfer.py)

A follow-up measured the 41 remaining original low-halfword sites and applied a third stock mask in the busiest member, quadruple-precision multiplication. Cubic then took 43,371,272 cycles. [Measured residual hardware headroom](quad-mask.md)

## Reproduce

Use the Cubic application assembly directory from its stock placement collection, the pinned GCC multiply assembly and shared header directory from its library-member reproduction, and the unchanged GCC division source from the WikiSort experiment. The runner checks GCC, the stock simulator, Spike, both library members, the original flat image and original counter record. It builds all three firmware variants and runs them serially. [Cubic stock collection](README.md) · [Multiply source](source-rewrite.md) · [Pinned division source and toolchain](../software/wikisort-divmask.md)

```sh
work=$(mktemp -d)
env -i PATH="$cross_bin:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout 290 "$py" -B scripts/pace-research/cubic_mask_transfer.py \
  --prefix "$cross_bin/riscv-none-elf-" --application "$cubic_application" \
  --member "$cubic_library/muldf3.s" --division-source "$gcc_source/libgcc/soft-fp/divdf3.c" \
  --headers "$cubic_library/source" --simulator "$stock/Vcore_top" \
  --spike "$spike_build/spike" --work "$work" > "$work/result.json"
cmp "$work/result.json" results/cpu-node-pace/cubic/mask-transfer.json
```
