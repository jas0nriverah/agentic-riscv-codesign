# ISAForge

Predict FPGA area for RISC-V custom instructions, then check the hardware tradeoff before adding them to a CPU.

![ISAForge pipeline: predict LUT4 area from circuit features, measure original RTL with Yosys, and compare error and hardware-budget fit.](docs/assets/area-pipeline.svg)

## Quick start

```sh
git clone https://github.com/jas0nriverah/agentic-riscv-codesign.git
cd agentic-riscv-codesign
./start.sh
```

Sets up Python → verifies artifacts → runs 32 real predictions. Requires Python 3.11+ and network for the first install; later runs work offline without FPGA tools.

| Command | Action |
| --- | --- |
| `./start.sh` | Verify and run the inference demo; save outputs under `generated/start/` |
| `./start.sh --check` | Check the environment and saved evidence without installing or writing |
| `./start.sh --test` | Run the full test suite, then the demo |

## Example

Estimate the area of `(in0 XOR in1) × 31`:

```text
Formula                              Predicted LUT4   Measured LUT4
mul(xor(in0,in1),addi(0,31))                  235.02             202
```

The prediction comes from the saved model; the measured value is a retained Yosys result. Predictions are estimates, not guarantees that a circuit fits a hardware budget.

## ML model

![217 circuit features feed a 300-tree ExtraTrees ensemble; averaged outputs estimate LUT4 area.](docs/assets/ml-model.svg)

## Improvements

![Separate studies show representation gains, an application-transfer regression, and arithmetic gains with worse underprediction.](docs/assets/model-improvement.svg)

Representation compares dual-graph with base; coverage studies compare base with added training data. These are separate benchmarks, not one learning curve.

## Results

Same **192 synthetic test circuits**, same **1,665 training circuits**, same measured FPGA target:

| Predictor | MAE ↓, LUT4 | MAPE ↓ |
| --- | ---: | ---: |
| **ISAForge base** | **32.16** | **43.63%** |
| Dual-graph control | 34.33 | 49.37% |
| Tuned operator-graph model | 46.34 | 75.63% |
| MasterRTL recipe adaptation | 61.47 | 85.67% |

MAPE compares each prediction with **measured LUT4 count**; it excludes six zero-area circuits, which remain in MAE. The MasterRTL row is our FPGA adaptation, not the paper's ASIC result. [Benchmark definitions](docs/benchmarks.md).

**Research status:** base remains the default; newer budget classifiers are not promoted. CPU measurements come from the provisional hardware track and feed the selection policies through `make hw-select`. [Results and limitations](results/README.md).

## Full pipeline

From benchmark programs to a measured custom instruction:

| Step | Command | Output |
| --- | --- | --- |
| Build and trace the 8 Embench programs on Spike | `make trace` | `generated/traces/` |
| Find candidate instructions | `make candidates` | `generated/candidates/` |
| Check which sites the rewriter can fuse | `make hw-placeability` | `hw/engine/results/placeability.csv` |
| Measure up to 3 picks on PicoRV32 | `make hw-measure CANDIDATES=<json>` | `generated/hw/engine/<id>/results.json` |
| Compare selection policies on the measured picks | `make hw-select PROGRAM=crc32` | `generated/hw/selection/` |
| Predict LUT4 area for a formula | `./start.sh` | `generated/start/` |

Needs xPack RISC-V GCC 15.2.0-1 and Spike; the hardware steps also need Verilator, Yosys and nextpnr-ice40 ([setup](hw/README.md#tools)). `make hw-tools` shows which versions a build would use. Every step uses the `.venv` from `./start.sh`. The LLM agent is not on main yet; see [team decisions](docs/decisions.md).

## Documentation

| I want to… | Guide |
| --- | --- |
| Understand the model | [Model pipeline](docs/model.md) |
| Run inference or troubleshoot setup | [Operations](docs/reproduce.md) |
| Understand MAPE and compare results | [Benchmarks](docs/benchmarks.md) · [Results](results/README.md) |
| Build and measure a custom instruction | [Hardware track](hw/README.md) |
| Contribute or reproduce an experiment | [Development](CONTRIBUTING.md) · [Research records](results/README.md#experiment-records) |
| Reuse code or cite the project | [Attribution and licensing](docs/reuse.md) |
