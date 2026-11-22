# Cubic stock qualification

A source-level follow-up reproduced the complete stock image and executed eight custom instructions in GCC’s soft-float library. These sites removed 78,720 retired instructions in Spike. The provisional core would have to retain 98.080% of its stock clock to convert their projected cycle savings into a speedup. [Measured source-rewrite replication](source-rewrite.md)

An earlier object-level follow-up identified eight of the hottest formula's sites in GCC's soft-float runtime, accounting for 78,720 stock executions. Even covering all 57 sites requires retaining 96.117% of the stock clock. The same instruction previously retained 95.527% on the archived core. Cubic's own modified clock remains unmeasured. [Object, linked PCs and timing sensitivity](library-object-identity.md)

Cubic is a weak choice for the next hardware experiment. At +250 integrated LUT4 the frequency policy and frozen structural-budget plus cycle policy select the same singleton for both the one- and three-build allowances. The stock comparison charges zero hardware opportunities. The strongest unfiltered cycle projection is 1.04040× at stock clock, but its 57 sites are outside the current assembly rewriter's scope. The only executable placement yields a modeled ceiling of **1.000000665×** at stock clock. [Frozen protocol](protocol.json) · [Qualification receipt](qualification.json)

The pinned stock PicoRV32 verified with 45,093,132 window cycles and 6,605,928 retired instructions. The first collector attempt passed its stock verifier and retired-count checks, then failed its historical absolute-PC join. The archived `__ieee754_pow` site at `0x80002514` and `0x8000251c` falls inside `__ieee754_acos` in the rebuilt link. Local-site mode checked the rebuilt PicoRV32 and Spike images against each other, observed the complete stock PC window on the same stock model, and extracted a new size-four inventory directly from this disassembly and trace. The observer reproduced the uninstrumented stock counters. All 195 labeled links were byte-identical to the rebuilt stock binary. [Preserved strict-join failure](attempt-1.log) · [Observer and site receipt](cubic-stock-and-sites.json) · [Local finder](cubic-local-candidates.json) · [Stock trace](cubic-stock-window-pcs.u32.xz)

Of 195 historical and 195 local formulas, 194 matched exactly with the same sizes, dynamic counts and heuristic savings. Only 145 formula records had identical absolute occurrence metadata. The local-only `add(addi(in0,-684),in1)` occurs in linked `__ieee754_rem_pio2` and has no eligible replacement or compatible frozen area point. Frozen points were joined only on the 194 exact formula identities; the earlier `add(addi(in0,1060),in1)` was absent from this local pool. [Placement table](cubic-placement.csv) · [Formula comparison](qualification.json)

| Fate of local finder sites | Site memberships | Membership-weighted projected retired instructions saved |
|---|---:|---:|
| Linked library code outside the assembly rewrite scope | 586 | 1,778,710 unplaceable |
| Legal application placement in `SolveCubic` | 1 | 30 placeable |
| Total | 587 | 1,778,740 |

Membership totals can include the same original instructions in different formulas. The rewriter also reported linker-relocation pseudo-matches with repeated marked PCs. These had no matching local finder occurrence, were rejected, and do not count as additional finder losses. The 586 lost memberships span 27 libm or soft-float/library functions, including `__adddf3`, `__divdf3` and `__muldf3`. [Loss reasons and function list](cubic-stock-and-sites.json)

| Allowance | Frequency | Structural budget and cycles | Projected cycles saved | Integrated LUT4 point |
|---:|---|---|---:|---:|
| 1 | `and(in0,addi(in1,-1))` | Same singleton | 30 | +102.56 |
| 3 | Same singleton, two empty slots | Same singleton, two empty slots | 30 | +102.56 |

The cutoff uses the unchanged archived resource point plus 45 LUT4 median integration overhead from 53 calibration cores excluding Cubic formula identities. The stock-clock estimate allows a clock loss of only **0.00006653%** at break-even. The cycle projection and uncalibrated area point provide no measured candidate cycles, routed speedup, or budget-fit result. [One-build policy orders](requests-1.json) · [Three-build policy orders](requests-3.json)

| Comparison set | Exact overlap / coverage for 195 fresh formulas | Single eligible formula |
|---|---:|---|
| Earlier Cubic isolated-area test | 194 | Present |
| Frozen resource-ridge training formula | 88 | Present |
| Exact seven-input resource-ridge vector | 173 | Present |
| Base217 training formula | 156 | Absent |
| Exact Base217 input vector | 169 of 194 with cached vectors | Absent |
| Integrated top-ten-placement sweep formula | 6 | Absent |

Cubic was part of the earlier isolated-area final cohort. This qualification is a workload replication. Neither the measured stock availability nor the candidate prediction establishes independent model transfer. [Model overlap and inputs](qualification.json)

## Reproduce

From the repository root, point `cross` to the pinned xPack `bin`, `embench` to the pinned sources, `model` to the existing stock simulation build directory, and `verilator_include` to the associated headers. Preserve the stock verifier check and complete observer. Local-site mode retains the raw little-endian uint32 PC stream losslessly as preset-3 XZ. Use `xz -dc` to recover it and compare the raw SHA-256 in the stock receipt.

```sh
scratch=$(mktemp -d)
host_gcc=$(dirname "$(command -v g++)")
env -i PATH="$cross:$host_gcc:/usr/bin:/bin" OMP_NUM_THREADS=1 \
  taskset -c 5 timeout -k 3 150 /usr/bin/python3 -B \
  scripts/selection-iterations/workloads/collect_embench_placement.py \
  --program cubic --local-sites --work "$scratch/work" --output "$scratch/local" \
  --embench "$embench" --prefix "$cross/riscv-none-elf-" --simulator "$model/Vcore_top" \
  --stock-model-directory "$model" --verilator-include "$verilator_include"
```

Take `v1.json` and `resource.json` from the historical revision and retain only Cubic records whose exact formulas occur in the fresh placement CSV, in source order. This replays the prebuild points and preserves the existing fallback for any missing compatible point. Pass the filtered files as `$v1` and `$resource`.

```sh
for builds in 1 3; do
  timeout 90 python3 -B scripts/replay_cycle_selection.py rank \
    --program cubic --placement "$scratch/local/cubic-placement.csv" \
    --original-points "$v1" --resource-points "$resource" \
    --cap 250 --builds "$builds" --stock-cycles 45093132 \
    --output "$scratch/requests-$builds.json"
done
```

The point files are under `b64716a2b94b332fdbced677869620bb949c073d:results/2026-10-13-prospective/final/inference/`. Resource-ridge overlap uses exact formula identity and the seven values returned by `isaforge.area_model_v2.resource_matrix` against the isolated training formulas used by `replay_cycle_selection.py`. Base217 overlap selects the mapping columns from the historical cached feature records and compares them with the saved base training matrix. [Historical compatibility and hashes](qualification.json)
