# LZ4 decoder: new application inventory

**The exact-syntax addition router misses commuted additions.** Before any model predictions or new labels, static extraction found nine distinct formulas, six normalized-new. The original targeted syntax covers zero; a label-blind commuted-form extension covers two of the six novel formulas.

| Inventory | Count |
|---|---:|
| Full extracted pool | 9 |
| Normalized-new formulas | 6 |
| Selected sample | All 6 novel formulas |
| Original addition-expert syntax matches | 0 |
| New commuted-syntax matches in sample | 2 |
| New predictions / measurements / fits so far | 0 / 0 / 0 |

The two newly matched formulas are `add(addi(in0,1260),in1)` and `add(addi(in0,1292),in1)`. Arithmetic commutativity motivates the extension, but we retain the original formula's partial-synthesis features rather than assuming matching netlists or cost. The other four novel formulas contain address-like constants and remain outside the addition expert's exact domain. Constants arising from this linked binary may change with code layout.

## Source and sampling

[LZ4 v1.10.0](https://github.com/lz4/lz4/tree/ebb370ca83af193212df4dcbadcc5d87bc0de2f0), revision `ebb370ca83af193212df4dcbadcc5d87bc0de2f0`, is retained with its library BSD license. The wrapper uses the upstream freestanding interface. RV32IM/ILP32 GCC15.2, O2 and linker section garbage collection retain `LZ4_decompress_safe`; memory routines use dummy linker addresses. **The ELF was disassembled, never executed.** This is no evidence of decoder correctness, dynamic instruction frequency or CPU speedup.

Extraction uses the same four-distinct-instruction bound and uniform static instruction counts as prior application work. Nine formulas are the output of this extractor/configuration, not all possible decoder computations. The inventory includes function membership and source/build hashes; `build-evidence.zip` preserves the ELF.

Protocol/source committed at `0d5837bc` before extraction: first up to eight novel targeted-domain formulas by SHA256, filling up to sixteen with novel non-domain formulas. With zero original-domain matches and six novel formulas, every novel formula is selected. No case was chosen using model output or a target label. The original zero-coverage result is retained.

## Next evaluation

Freeze original targeted-router and commuted-router outputs on all six selected formulas, then measure the six original RTL circuits. Report support/abstentions and conditional errors with common denominators, plus the two-case syntax subgroup separately. The extension was designed after seeing this unlabeled application inventory, so this is label-blind application adaptation, not a wholly untouched-source benchmark. Six related static circuits cannot establish deployment safety.

`commuted_add_router.py` keeps the original inference path outside its added syntax and preserves explicit abstention. Eight targeted tests pass, including original-feature preservation, operand independence, unchanged existing syntax, and no fallback on abstention. No production promotion.
