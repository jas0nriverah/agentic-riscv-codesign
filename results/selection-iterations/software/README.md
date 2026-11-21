# WikiSort direct-input software alternative

Deleting the two stack adjustments in WikiSort’s `TestCompare` saved **118,758 window cycles and 39,586 retired instructions** on the stock PicoRV32. Stock and edited binaries both passed Embench’s `verify_benchmark`. At the stock clock this is **1.01747×**, with zero added LUT4. The archived singleton saved 19,793 cycles at +51 LUT4 and scored 0.9857× under the archived clock rule. [Stock and edited counters](wikisort-stock-rewrite.json) · [Singleton receipt](../../../hw/engine/results/builds/4ceca1e6e8b1.json)

| WikiSort build | Window cycles | Retired instructions | Added LUT4 | Speedup |
|---|---:|---:|---:|---:|
| Stock | 6,916,129 | 1,182,160 | 0 | 1.00000× |
| Archived custom instruction | 6,896,336 | 1,162,367 | 51 | 0.9857× |
| Stock with the assembly pair deleted | 6,797,371 | 1,142,574 | 0 | 1.01747× |

The decoded RV32 formula `addi(addi(in0,-16),16)` returns `in0` for every 32-bit input. The actual source and destination are both `sp`. The intervening `slt a0,a0,a2` has no stack or memory access. The existing rewriter establishes that the temporary value of `sp` has no other observer between the adjustments. Its custom instruction would be a self-copy, so the replacement needs zero instructions. The edited binary retains the compare and return, and the observed savings reconcile with the archived 19,793 window executions at six cycles and two retired instructions each. Only `TestCompare` was edited. The archived `Range_length` and `MakeRange` sites had zero window executions. [Exact before and after disassembly](wikisort-stock-rewrite.json) · [Site legality checks](../../../hw/engine/rewrite.py)

The diagnostic proves two projections in 348 program–candidate rows. One is among the 213 rows with an executed fusion placement, and one is among the 70 archived shortlist rows. The second, WikiSort rank 141, is `or(slli(addi(0,0),20),in0)`. It returns `in0`, but the only discovered site is in `__floatsidf`, outside the assembly the rewriter sees. Its source and destination or a legal edit remain unverified. The formula proof uses exact decoded RV32 normalization and bit identities. A proof covers the entire result for all inputs, and unmatched formulas are inconclusive. Site-level results assume ordinary execution on the stock core without IRQs and exclude observation of timing, instruction addresses and retirement counters. [Inventory and site evidence](inventory.json) · [Diagnostic](../../../isaforge/software_dominance.py)

Pass `--software-alternatives` to `scripts/replay_cycle_selection.py rank` to annotate picks that provably return an input. The annotation requests a local assembly check for placement, intermediate liveness and source and destination registers. A legal site with different registers needs a single `addi rd, rs, 0`. The annotation leaves pick ordering and build eligibility unchanged. [Ranking command](../../../scripts/replay_cycle_selection.py) · [Regression tests](../../../tests/test_software_dominance.py)

## Reproduce the evidence

Run from the repository root with the Python environment installed using `pip install -e '.[dev]'`.

```bash
out=results/selection-iterations/software
receipt=hw/engine/results/builds/4ceca1e6e8b1.json
python -m scripts.report_software_dominance --receipt "$receipt" | cmp - "$out/inventory.json"
python -m pytest -q tests/test_software_dominance.py tests/test_cycle_selection.py tests/test_candidates.py tests/test_tracing.py
```

The stock replay uses Embench commit `0466a18e4f6b47e19598d7c6ba72916d54b68f65`, xPack GCC `15.2.0-1` and the Verilator executable from the OSS CAD Suite `2026-10-19` Linux x64 distribution. The Verilator binary, GCC driver, `cc1`, binutils, core RTL and harness hashes matched the archived tool or input hashes. The C build and assembly roundtrip had identical binary hashes. The recompiled control’s site PCs, status, cycles and instret matched the historical receipts before the edit. The two new simulation runs used the same newly compiled, unmodified stock simulator with a 20 million cycle limit each. Building the stock simulator with one compile job took 7.80 seconds with GNU C++ 12.3.0. One complete measurement took 8.91 seconds, and a repeat produced identical JSON. The runs used the current CPU allocation with no extra Slurm worker or FPGA synthesis or route. [Tool and input pins](../../pace-cycle-selection/native/environment.json) · [Archived stock counters](../../../hw/results/baseline.csv)

Point `cross` to the xPack `bin` directory, `embench` to the pinned checkout, and `cad` to the directory containing `bin/verilator`. A previously built stock simulator from these inputs can be reused. The simulator executable hash can vary if rebuilt in a different directory or with a different host compiler. Compare the linked image hashes and counters for replay parity.

```bash
audit_python=$(command -v python)
work=$(mktemp -d)
printf '%s  %s\n' 70e348de5e4f4b12d2224d0d8dea2a381ec4240e3030429b05802e840c276909 \
  "$cad/libexec/verilator_bin" | sha256sum -c -
timeout 120 "$cad/bin/verilator" --cc --exe --build -j 1 -O3 -Wno-fatal \
  --top-module core_top -CFLAGS -std=c++17 --Mdir "$work/sim" \
  "$PWD/hw/rtl/picorv32.v" "$PWD/hw/rtl/core_top.v" "$PWD/hw/sim/core_sim.cpp" -o Vcore_top
timeout 90 env -i PATH="$cross:/usr/bin:/bin" "$audit_python" -m scripts.measure_wikisort_software \
  --cross-bin "$cross" --embench "$embench" --simulator "$work/sim/Vcore_top" \
  --work "$work/measure" > "$work/replay.json"
```

The pinned distributions are available directly from their maintainers. [Embench source](https://codeload.github.com/embench/embench-iot/tar.gz/0466a18e4f6b47e19598d7c6ba72916d54b68f65) · [xPack GCC Linux x64](https://github.com/xpack-dev-tools/riscv-none-elf-gcc-xpack/releases/download/v15.2.0-1/xpack-riscv-none-elf-gcc-15.2.0-1-linux-x64.tar.gz) · [OSS CAD Suite Linux x64](https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-10-19/oss-cad-suite-linux-x64-20261019.tgz)
