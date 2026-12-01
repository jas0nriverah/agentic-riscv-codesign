# ISAForge

**Which custom instruction is worth adding to a RISC-V processor when only a few FPGA builds are affordable?** ISAForge uses program traces, a learned area estimate and a cycle model to choose which candidates to measure. The target is a PicoRV32 core on a Lattice iCE40 HX8K. A candidate earns its place by running the verified program faster within a limit on added FPGA area.

## Agent architecture

```mermaid
flowchart TD
    trace["Spike trace of the stock program"] --> sites["Find recurring operations at replaceable sites"]
    sites --> proposal["Candidate instruction and software rewrite"]
    agent["GPT-assisted research: propose rewrites, RTL and tests"] --> proposal
    proposal --> check["Check semantics and valid placement"]
    check --> area["ExtraTrees: estimate isolated LUT4 area"]
    check --> cycles["Cycle model: count executions × cycles saved per site"]
    area --> select["Selector: rank feasible gains under the build budget"]
    cycles --> select
    select -->|Request a build| measure["Verify execution, map the core and route competitive designs"]
    measure -->|Update best measured design| select
    select -->|Stop| best["Return fastest verified design under cap, including stock"]
```

GPT agents assisted the research team with candidate rewrites, implementation and tests. The build selector uses an explicit decision rule. For each candidate, it averages the improvement over the best design seen so far across paired historical area and clock errors. Samples that exceed the area cap contribute zero. The selector stops when the build allowance is spent or no candidate offers positive expected improvement. [Selection protocol](results/cpu-node-pace/build-acquisition/protocol.md) · [Objective and equations](docs/optimization-math.md)

## Methodology and findings

| Experiment | Finding | Evidence |
| --- | --- | --- |
| **Build selection** · 8 Embench programs × 4 area caps, up to 3 requests per case | Expected improvement and fixed cycle-first ordering both found the best feasible design on the measured shortlist in **32/32** replays. Expected improvement used **53 vs. 84 simulations**. Both used 53 integrated maps and 477 seed routes. | [Decisions and stage counts](results/cpu-node-pace/build-acquisition/README.md) |
| **Processor performance** · shared signed-16 multiplier, +250 LUT4 cap | At **+154 integrated LUT4**, the core achieved **1.4763×** on optimized matmult and **1.4388×** on optimized EDN. On H.264 the clock penalty outweighed the cycle savings, so the selector kept stock. | [Paired ten-seed measurements](results/cpu-node-pace/hard-carry/README.md) |
| **Isolated area prediction** · 1,665 training circuits, 192 held-out synthetic circuits | The 300-tree ExtraTrees model used 217 features and achieved **32.16 LUT4 mean absolute error**, compared with 34.33 for the dual-graph control and 61.47 for the FPGA adaptation of MasterRTL. | [Model](docs/model.md) · [Benchmark definitions](docs/benchmarks.md) |

**How a build is scored.** Verilator supplies program cycles, Yosys supplies the area added to the stock core, and nextpnr supplies the median clock across ten routing seeds for a winning design. The score multiplies the stock-to-candidate cycle ratio by the candidate-to-stock clock ratio, capped at one for the clock term. Stock scores 1× and costs zero additional LUT4. [Worked matmult example](docs/optimization-math.md)

**Scope of the evidence.** The eight programs yielded 348 candidate entries. The measured shortlist contained 70 program–candidate pairs representing 60 distinct cores. The 32 replays reuse these programs at four caps and include four empty-pool cases. The results establish performance on that shortlist. A separate CRC32 study reached **1.5945× over optimized software** at +624 LUT4, or **2.2591× over the original program** when software optimization is included, using archived routed clocks. [Cohorts, baselines and limitations](results/PACE.md)

## Reproduce the area demo

From a fresh checkout with Python 3.11+ and network access for the first install, run

```sh
git clone https://github.com/jas0nriverah/agentic-riscv-codesign.git
cd agentic-riscv-codesign
./start.sh
```

The demo verifies the saved model and benchmark evidence, runs **32 predictions** on cached circuit features, and writes predictions and a summary under `generated/start/`. It runs locally without FPGA tools or model API credentials. Use `./start.sh --check` to verify the environment and `./start.sh --test` to run the tests followed by the demo. [Setup and troubleshooting](docs/reproduce.md)

For the **selection experiment**, replay the published shortlist decisions from the checkout root and compare the output against the archived result.

```sh
study=results/cpu-node-pace/build-acquisition
.venv/bin/python scripts/pace-research/build_acquisition.py --replay "$study/points.json" > generated/decisions.json
cmp generated/decisions.json "$study/decisions.json"
```

## Research materials

- [Hardware guide](hw/README.md) for workload extraction, processor integration and native measurements.
- [Experiment index](results/README.md) for datasets, model comparisons and validation records.
- [Development guide](CONTRIBUTING.md) for tests and reproducibility requirements.
- [Attribution and reuse](docs/reuse.md) and [citation metadata](CITATION.cff).

ECE 4803 · Sooraj Tharumia, Jason Rivera-Hernandez and Yuuto Matsuki · November 2026
