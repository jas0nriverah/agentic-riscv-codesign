# Can a larger real-program candidate pool change the build decision?

The archive has 348 program–formula entries, 309 distinct formulas and eight programs. Testing more legal operand bindings recovered executed work for 41 previously unplaceable entries. Widening selection from the archived shortlist to all 348 entries changed six of 32 first requests. Two of those requests, on CRC32, selected the same multiply-add at different area caps. It costs +690 integrated LUT4. At +500 a different frozen area model picked a verified +51 LUT4 alternative on build one. Matched stock software also improved on matmult-int, WikiSort and Cubic.

| Original program | Inventory entries | Originally unplaceable | Recovered by binding | Original exact placements with measured hardware¹ | First request changed after expanding the pool |
|---|---:|---:|---:|---:|---|
| [AHA-Mont64](aha-mont64.json) | 20 | 2 | 0 | 10 | None |
| [CRC32](crc32.json) | 17 | 3 | 1 | 11 | +500 and +750 |
| [EDN](edn.json) | 24 | 7 | 0 | 11 | None |
| [Huffbench](huffbench.json) | 20 | 4 | 1 | 10 | None |
| [Matmult-int](matmult-int.json) | 1 | 1 | 0 | 0 | No eligible request |
| [Nettle-AES](nettle-aes.json) | 52 | 5 | 0 | 12 | None |
| [Nettle-SHA256](nettle-sha256.json) | 67 | 10 | 1 | 11 | None |
| [WikiSort](wikisort.json) | 147 | 103 | 38 | 14 | All four caps |

¹ Each row counts program–candidate memberships. Historical singleton builds often ran all eight programs. The full join checked 520 program runs from 65 distinct verified physical cores. Of these, 79 matched an exact formula with an executed placement under the original rewriter. Nine are outside the 70-row measured top-ten sweep. None raises its program’s archived oracle at any cap. The remaining 134 eligible original memberships lack an exact hardware outcome. The updated firmware used by the new binding and early placement policies has separate provenance. The original 135 zero placements fall to 123 at a later revision with a changed rewriter. [Original measured join and ceilings](original-measured.json) · [Placement revision cross-check](../../pace-hardware-selection/placement-crosscheck.json) · [Original per-decision scores, opportunities and failures](../../pace-hardware-selection/decisions.json)

## What the full-inventory policies see

Both pools use the same singleton-per-request rule, the same held-out integrated area offset and the same traced input binaries. Each candidate may operate on its own formula or on a logical operation proven equivalent under a supported port binding, including tying inputs or supplying register zero. The rewriter checks that each selected site is legal and accounts for overlapping replacements once. It independently linked the marked program for each candidate in both placement modes. All 696 marked flat images matched their stock bytes. Replaying the eight stock programs reproduced their archived cycles, retirements and ordered PC traces.

To choose a request, first minimize predicted area above cap, then maximize modeled cycles saved, then retired instructions saved, then sort by canonical formula. Positive modeled work is required. The first entry in each ordered prefix is the one-build request. Three-build policies take up to three entries. Outcome columns are opened only in the separate historical audit. Missing forecasts receive zero predicted excess in one comparison. The other requires a known point in both pools. Nine of the 348 entries lack the resource forecast, including five with positive placement. All ranks, formulas, source hashes, original executed counts and projected values appear in the linked per-program files.

All 41 recovered entries required a proven binding and were recovered even with ordinary placement. Allowing early input capture separately increased modeled cycle savings for 13 entries and changed zero first requests. Comparing the shortlist to the full pool with early capture changed 10 of 32 three-request sets with optimistic missing forecasts, or 14 when both pools require forecasts. Both treatments changed the same six first requests. A timing-adjusted score for revised firmware requires verified cycles on that placement and the matching physical core. Program follow-ups were selected from the archive for diagnosis. Matmult-int had an empty pool and WikiSort had a known linked-library placement gap. Their results establish performance on these inputs.

## Which modeling decisions mattered?

**CRC32, +500 LUT4, one build.** The simple constant multiply and the multiply-add with its second operand bound to zero compile to byte-identical fused firmware on this workload. Each targets 174,080 multiplies and models 7,137,280 cycles saved. The archived ridge points plus held-out offset predict +300 and +334 integrated LUT4. Both appear to fit, so the formula tie-break picks the multiply-add. Its verified physical cost is +690. The attempt leaves stock at 1.0000×. The frozen base217 points with the same offset predict +620 and +681. The resulting first choice costs +51 LUT4 and ran the original program in 21,068,751 cycles at 62.23 MHz, for a measured 1.0661×. Both decisions use pre-build information. Some selected formulas occur in the area model’s training set. The later software-only CRC32 baseline already achieved 1.4169×. [Ranks, firmware identity and formal checks](crc32-binding.json) · [Faster CRC32 software](../software/crc32-joint.md)

**CRC32, +750 LUT4.** Both large cores fit. The simple multiplier ran the program in 15,324,111 cycles at 60.35 MHz, scoring 1.4388×. The +690 core routed at 60.70 MHz. On its original archived firmware it executed zero custom operations. The two historical engines have identical PCPI outputs and related next state after reset whenever recognized operations receive zero on the second input. The proof finds a counterexample when that restriction is removed. With identical rebound firmware, equivalent elaborated wrappers and matching CPU and simulator sources, the inferred score for the +690 core is 1.4471×. A direct integrated execution of its rebound firmware remains outstanding. The archive uses ten-seed timing, with the candidate period floored at the stock period, on PicoRV32 with ENABLE_MUL=1, ENABLE_DIV=1, ENABLE_FAST_MUL=0 and iterative shifts. [Physical receipts and inference boundaries](crc32-binding.json)

**WikiSort.** The expanded first requests on the old firmware include 19,793 executions of a redundant stack adjustment already removed by a zero-LUT software edit. Re-extracting on the improved firmware instead identified 16 low-halfword sites in linked compiler support code. Making the register mask available in the stock multiply and divide routines saved 196,000 additional measured cycles. A five-cycle hardware instruction at those same sites projects only 176,000 cycles saved even at stock clock. Keep the software implementation as the incumbent. [Stock cycle counts and outputs](../software/wikisort-divmask.md)

**Matmult-int.** The sole archived formula still has no executable placement, while the real program executes 368,000 multiplies. Blocking two output columns reduced measured stock cycles from 26,300,272 to 22,545,062 at zero extra area. The existing signed-16 serial unit can replace both multiply instructions in the private blocked kernel. A same-layout, two-word patch reproduced all 2,495,000 Spike commit effects and all 46 timed output matrices. Its 15,553,062-cycle estimate requires 68.99% of the stock clock to break even against blocked software. Integrated area and routed performance remain open. [Software measurement](../software/matmult-two-column.md) · [Functional verification](../software/matmult-serial-spike.json) · [Shared EDN and matmult build preflight](../narrow-multiply/matmult-transfer.md)

**Cubic transfer.** Applying the same multiply and divide edits used for WikiSort, with the same compiler, reduced Cubic from 45,093,132 to 43,959,272 stock cycles (1.02579×). All 92,560 results on the 16 edited sites matched. Hardware with the existing five-cycle interface could save a modeled 1,018,160 cycles at these sites at stock clock. Software saved 1,133,860. The remaining 41 Cubic low-halfword sites are outside the comparison. Cubic had already informed the library-placement study. [Matched transfer measurements and replay](../cubic/mask-transfer.md)

## How much additional data would inform a build?

For the original exact-formula firmware, the pre-build point cycle estimate matched 77 of the 79 executed measurements. All 79 satisfy the optimistic bound that maximizes shift cost and ambiguous duplicated operations. Among the 134 unmeasured original placements, only 13 could beat their measured per-program incumbents to the archive’s four-decimal precision, even assuming they all fit and retain stock clock. Twelve are SHA-256 and one is EDN. Their strongest ceilings are respectively 1.0537× and 1.0107×. Separate experiments on those programs already produced a measured 1.2430× SHA singleton and a 1.0580× EDN software improvement. The SHA experiment has its own stock clock. These are comparisons of opportunity on these workloads. The ceilings depend on the cycle model and original firmware. [Conditional ceiling by candidate and cap](original-measured.json) · [Measured SHA](../measurement/validation.json) · [EDN software](../software/edn-fir-unroll.md)

One frozen inference pass on the actual inventory could serve 339 of 348 memberships from exact release descriptors. Holding the common supported pool fixed, changing from ridge to base217 changed three of 32 first requests. CRC32 and WikiSort demoted the same expensive core at +500. At +100 on EDN the rebuilt firmware matched the historical placements. The first-build result rose from 1.0050× to 1.0060×. At +500 on WikiSort the forest’s replacement fits at +82 LUT4, but its conservative cycle model and measured 57.79 MHz yield at most 0.9433× on the original workload. The nine unsupported entries and training overlap constrain the conclusion. This identifies real boundary cases for model work before spending labels on 10,000 synthetic circuits. [Inference command and coverage](base217-rerank.md) · [All three changed first requests and their hardware consequences](changed-first-requests.md)

## CPU use

The eight stock replays and 696 marked-image comparisons took **229.75 seconds elapsed and 224.15 worker CPU seconds** in sequence on one Xeon Gold 6226 core. The existing PACE ICE allocation had 12 CPUs and no GPU. The full study used at most two CPU workers, with zero additional queue time. The elapsed times here measure software and verification throughput. The study added no integrated FPGA builds or routes and measured no cross-host throughput ratio. [Stage times, allocation and regression](run.json)

## Reproduce

Run on an allocated CPU from the repository root. The stock-workspace command in the early-capture study regenerates the per-program assembly, ELF and trace in `$raw/$program`. Use its hash-pinned compiler and stock observer. Set `$out` to a new empty directory, `$py` to the environment's interpreter and `$cpu` to a permitted CPU. The archive-only scan and decision tests require no FPGA tools. [Stock workspace and exact tool paths](../early-capture/README.md) · [PACE run record](run.json)

```bash
set -euo pipefail
r=scripts/pace-research
study=results/cpu-node-pace/open-inventory
"$py" "$r/original_pool_opportunity.py" | cmp - "$study/original-measured.json"
runner=(env -i PATH="$cross:/usr/bin:/bin" LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" taskset -c "$cpu")
for program in aha-mont64 crc32 edn huffbench matmult-int nettle-aes nettle-sha256 wikisort; do
  mkdir "$out/$program"
  "${runner[@]}" timeout 240 "$py" "$r/open_inventory.py" --program "$program" \
    --raw "$raw/$program" --work "$out/$program" --cross "$cross" --embench "$embench" \
    --observer "$observer" --yosys "$cad/bin/yosys" | cmp - "$study/$program.json"
done
mkdir "$out/crc-proof"
"${runner[@]}" timeout 120 "$py" "$r/crc32_bound_choice.py" --raw "$raw/crc32" \
  --work "$out/crc-proof" --cross "$cross" --yosys "$cad/bin/yosys" | cmp - "$study/crc32-binding.json"
"$py" -m pytest -q tests/test_open_inventory.py
```
