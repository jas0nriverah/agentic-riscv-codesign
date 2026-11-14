# New-application transfer: jsmn JSON parser

The original 1,937-row packed model remains best on this new application sample. Both acquisition variants improve over the 1,953-row coverage baseline but do not improve over the original control.

| Model | MAE, packed cells | Worst underprediction | Worst overprediction |
|---|---:|---:|---:|
| Original control | 2.2171 | 18.3467 | 1.6200 |
| Arithmetic coverage | 2.3561 | 18.4000 | 2.0767 |
| Disagreement acquisition | 2.2432 | 18.3600 | 2.3733 |
| Stratified-random acquisition | 2.2440 | 18.3833 | 2.2983 |

Every arm has zero false acceptances/rejections at caps32/64/128. Both frozen disagreement-deferral policies request zero measurements. This small no-error panel does not certify safety or demonstrate savings versus a measured baseline. All models share a substantial miss on `sll(in0,addi(in1,-92))`: measured 179 cells, original prediction 160.6533. Budget agreement is compatible with numerical error when both values lie above the tested caps.

Source: [jsmn](https://github.com/zserge/jsmn/tree/25647e692c7906b96ffd2b05ca54c097948e879c), pinned commit `25647e692c7906b96ffd2b05ca54c097948e879c`; source and MIT license are retained here. GCC15.2, RV32IM/ILP32, O2, freestanding/no-builtin. Static extraction finds 22 formulas, 17 absent from recorded history. Select 16 by SHA256 order before predictions or labels. The seventeenth remains outside this panel. The parser ELF is compiled for disassembly only and never executed; uniform synthetic visits do not represent runtime frequency, hotness, input distributions or speedup.

Source/formula plan committed at `82b61b4b`; all four prediction arrays and policy decisions committed at `68fd0ec5` before measurement. All four models exactly replay previous consumed predictions. Four fixed 300-tree fits, one worker, 16 target syntheses and pack jobs plus feature extraction. All 5,696 sampled RTL checks pass; every packed count agrees with its archived netlist and utilization log. [Audit](audit.json), [compiled ELF](build-evidence.zip), [predictions](packed-freeze.json), [outcomes](outcome.json).

This is a new application source and exact-formula holdout, but only one compiler configuration, 16 related static computations and one application. Exact novelty does not prove semantic independence. No model is promoted, and synthetic acquisition gains do not establish broad application transfer. The next model investigation should address the shared variable-shift miss while preserving this now-consumed application's accuracy.

Reproduce `jsmn_transfer.py prepare`, `freeze`, `test` in a clean checkout without outputs and with the declared RISC-V compiler. Commit predictions before target measurements. Packing measures isolated iCE40 cells, not routed CPU resources or timing.
