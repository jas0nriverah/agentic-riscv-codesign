# Held-out xxHash32 application: coverage audit

**The current pre-LUT expert covers0 of41 extracted computations.** All candidates fall outside at least one training coordinate range and therefore use the unchanged count forest. There is no residual-model application accuracy gain to claim.

| Inventory | Count |
|---|---:|
| Complete static candidate pool | 41 |
| Absent from normalized recorded history | 32 |
| Hash-selected target-measurement sample | 16 |
| Inside frozen training ranges | 0 |
| Fallback forest predictions | 41 |

Source: [xxHash v0.8.3](https://github.com/Cyan4973/xxHash/tree/e626a72bc2321cd320e953a0ccf1584cad60f363), pinned revisione626a72bc2321cd320e953a0ccf1584cad60f363. The unmodified header and BSD2-Clause license are retained. A small wrapper exposesXXH32 with64-bit and streaming variants disabled. RV32IM/ILP32 GCC15.2,O2; static four-instruction candidate extraction with uniform instruction counts. The ELF is archived and only disassembled, never executed; memcpy has a dummy address. No hash-correctness, runtime-frequency, CPU timing or speedup claim.

Inventory and first16 normalized-new formulas by SHA256 were committed ata0f93e71 before model predictions or target labels. The full41-case partial-synthesis feature pass took17.71seconds on one worker,zero fits. `coverage.json` retains every formula, feature vector, prediction, support decision and source/model/tool hashes. The entire pool is reported, including constants and unfamiliar multiplication/composition cases; none were filtered using predicted performance.

No target area labels have yet been generated for this application sample. Next measure the frozen16-case sample to quantify fallback behavior; do not replace it after seeing predictions. Any subsequent training expansion consumes those labels and requires another independent application evaluation. This coverage failure limits the prior synthetic results rather than negating their recorded accuracy gains.
