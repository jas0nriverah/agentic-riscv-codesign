# Specialist applicability versus extraction size

The successful comparator expert has **no demonstrated application coverage** in these three recorded workloads. All12 eligible synthetic validation formulas have five distinct operation nodes, while the application studies extracted at most four instructions per candidate.

| Application | Candidates, max4 | Candidates, max5 | Shift eligible, max4 / max5 | Comparator eligible, max4 / max5 |
|---|---:|---:|---:|---:|
| QOI | 70 | 76 | 0 / 0 | 0 / 0 |
| jsmn | 22 | 22 | 2 / 2 | 0 / 0 |
| heatshrink decoder | 24 | 24 | 0 / 0 | 0 / 0 |

The counts cover complete static extraction pools, not only the novel/measured subsets from prior studies. Each binary SHA256 matches its archived application receipt. Both extraction limits use identical binary bytes, symbols, uniform visit counts and extractor version; every max4 formula remains in max5. Six additional QOI formulas appear, but none match the comparator expert. Merely raising the extraction limit does not establish useful coverage.

Two tests exercise the actual extractor on a five-instruction comparator example and verify common-subexpression counting. At max4 the example cannot enter the expert; at max5 it can. A shared-offset expression can require only four distinct nodes, so this is not a claim that every possible expert-eligible expression requires five instructions. Compiler optimization, instruction availability and basic-block constraints also affect reachability.

No fits or synthesis jobs; binaries were disassembled, never executed. `outcome.json` retains all formulas, eligibility counts, source hashes and the synthetic operation counts; `binaries.zip` retains the exact three binaries. These are previously used workloads, not new independent applications or runtime-weighted coverage.

**Research implication:** keep the synthetic89.28% gain scoped to its panel. Before more specialist tuning, align the candidate generator and model evaluation population, and prioritize patterns actually present in application extraction. Five-operation support is available in the extractor's existing CLI, but study defaults were not changed. Any larger extraction study needs separate compute/coverage accounting and new frozen accuracy validation.
