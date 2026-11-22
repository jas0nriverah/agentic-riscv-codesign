# Cubic’s hottest excluded library object

The leading blocked formula, `srli(slli(in0,16),16)`, has 57 sites and 159,170 executions in the verified Cubic stock trace. Eight sites and **78,720 executions** come from `libgcc.a:muldf3.o` in `__muldf3`. This is GCC’s soft-float runtime, separate from newlib’s `libm.a`. The other 49 formula sites were not part of the object-identification check. [Stock qualification](README.md) · [Exact object and site evidence](library-object-identity.json)

The object-to-ELF check accounted for all 489 linked words in `__muldf3`. It matched 410 unrelocated words, checked the instruction operands and linked targets for 75 direct branch or jump relocations, and checked four `auipc`/ `jalr` call pairs that shrank to `jal` instructions targeting the linked `__clzsi2`. The text shrank from 1,972 to 1,956 bytes. All eight stock sites have exact object-word, linked-PC, and observed execution-count matches. The rewriter’s local checks accepted all eight when supplied with the exact decoded stock blocks. This does not establish that the source-based rewriter can emit a modified object or rebuild stock unchanged.

The pinned compiler distribution supplies the relocatable object and its symbol and relocation tables, but no source or LTO input for this member. The existing rewriter expects compiler-produced text assembly and assembles it again to obtain its line listing. Its normal link picks up libgcc after that rewrite step. Extracting or disassembling an archive object does not supply the original assembler source. Forwarding a disassembly to this interface would require reconstructing local labels, instruction relocations and relaxation behavior. The read-only mapping for this one object supplies evidence of identity without adding a binary rewriter.

| Assumed coverage | Estimated cycles saved | Ceiling at stock clock | Minimum clock retention to beat stock | Speedup at archived ratio |
|---|---:|---:|---:|---:|
| Eight authenticated `__muldf3` sites | 865,920 | 1.01958× | 98.080% | 0.97397× |
| All 57 finder sites, an optimistic upper coverage case | 1,750,870 | 1.04040× | 96.117% | 0.99386× |

The exact same singleton formula was previously verified on EDN as build `97f20cdf7631`, using +49 LUT4 and routing at 58.73 MHz against 61.48 MHz stock. Its historical clock ratio was **95.527%**. Even the full-coverage cycle projection falls below stock at that ratio. These estimates test sensitivity to a clock ratio from another environment. The experiment measured no Cubic fused cycles, area or routing. The available evidence does not justify building a library relocation system for this candidate. [Archived EDN singleton](../../../hw/engine/results/builds/97f20cdf7631.json)

## Reproduce

Set `toolchain` to the pinned xPack GCC distribution root and `stock_elf` to `pace-stock.elf` from the Cubic qualification. The diagnostic hashes the flat image before using the retained stock PC trace.

```sh
timeout 60 python3 -B scripts/pace-research/cubic_libgcc_sites.py \
  --prefix "$toolchain/bin/riscv-none-elf-" \
  --libgcc "$toolchain/lib/gcc/riscv-none-elf/15.2.0/rv32im/ilp32/libgcc.a" \
  --stock-elf "$stock_elf" \
  | cmp - results/cpu-node-pace/cubic/library-object-identity.json
```

The diagnostic uses binutils reads only. It ran no compiler, linker, simulator, integrated build or new route.
