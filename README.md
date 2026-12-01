# ISAForge

**Build selection for RISC-V custom instructions.** ISAForge ranks candidate instructions by expected program speedup under an FPGA area cap. It combines stock execution traces, a learned area model and measurements from PicoRV32 on the Lattice iCE40 HX8K.

[Replay the study](#replay-the-study) · [Hardware guide](hw/README.md) · [Experiment records](results/README.md) · [MIT license](LICENSE)

## Agent architecture

![A checked instruction rewrite feeds area and cycle models. The selector requests hardware measurements until it returns the fastest verified design within budget, including stock.](docs/assets/agent-architecture.svg)

GPT agents helped propose rewrites and implement RTL and tests. The selector ranks builds by expected improvement, using earlier area and clock measurements to estimate the chance that a candidate fits and beats the current design. [Selection rule](results/cpu-node-pace/build-acquisition/protocol.md) · [Scoring equations](docs/optimization-math.md)

## Results

Across eight Embench programs and four area caps, both policies recovered the best measured feasible choice in **32 of 32 replays**, with up to three build requests per case. Expected improvement saved **31 program simulations**. [Per-decision records](results/cpu-node-pace/build-acquisition/README.md)

| Build policy | Simulations | Integrated maps | Seed routes |
| --- | ---: | ---: | ---: |
| Fixed cycle-first order | 84 | 53 | 477 |
| Expected improvement | **53** | 53 | 477 |

- **Processor performance.** A shared signed-16 multiplier cost 154 extra LUT4s and delivered **1.4763×** speedup on optimized matmult and **1.4388×** on optimized EDN. Stock won on H.264 after accounting for clock speed. [Ten-seed hardware study](results/cpu-node-pace/hard-carry/README.md)
- **Area prediction.** The model’s mean absolute error was **32.16 LUT4s** on 192 held-out synthetic circuits after training on 1,665 circuits. [Model and comparison benchmarks](docs/benchmarks.md)

## Limitations

- **Shortlist coverage.** The traces yielded 348 candidate entries. Only 70 program–candidate pairs, covering 60 distinct cores, entered the measured shortlist. A better design could exist outside it. [Candidate inventory](results/PACE.md)
- **Generalization.** The 32 cases reuse eight programs at four budgets. Four cases had no eligible candidate and returned stock. Performance on new programs, other processors and combinations of instructions remains open. [Replay cohorts](results/cpu-node-pace/build-acquisition/README.md)
- **Budget uncertainty.** The model predicts isolated instruction area. Integration changes area and timing. In a one-build CRC32 trial near the budget boundary, the selector requested a +624 LUT4 core that exceeded the cap. [Budget-boundary analysis](results/cpu-node-pace/build-acquisition/cap-edges.json)
- **Hardware evidence.** Speedups use simulated cycles and routed clock estimates. Board-level timing, power and ASIC behavior are outside this evaluation. [Measurement protocol](docs/optimization-math.md)

## Replay the study

From a full Git clone with Python 3.11+, Git, Bash and Make installed, run

```sh
make selection-replay
```

This recomputes the selector’s decisions from archived measurements and checks them byte for byte. It uses the Python standard library and runs without an FPGA toolchain. For a local check of the learned area model, use the [cached inference demo](docs/reproduce.md#start-locally).

## Contribute and cite

[Development guide](CONTRIBUTING.md) · [Citation metadata](CITATION.cff) · [Third-party notices](docs/reuse.md)

Sooraj Tharumia, Jason Rivera-Hernandez and Yuuto Matsuki · ECE 4803 · November 2026
