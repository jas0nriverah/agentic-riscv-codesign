# Replacing eight low-halfword sites with stock AND on WikiSort

WikiSort’s timed sort took **6,718,971 stock PicoRV32 cycles** after a software change inside GCC’s double-precision multiplier. This saved 78,400 cycles over the verified 6,797,371-cycle software baseline, giving **1.01167×** on the same core. The two software edits together give **1.02934×** over the original 6,916,129-cycle program. Both binaries passed Embench’s verifier in PicoRV32 and Spike. This used the existing stock simulator and zero candidate builds. [Measurements](wikisort-mask.json) · [Earlier software baseline](wikisort-after-software.md)

The earlier finder ranked low-halfword extraction first after the stack edit, with 16 executed sites and zero application-assembly placements. Eight sites belong to `__muldf3` and eight to `__divdf3`. The experiment used the eight inside the previously reconstructed GCC multiply member. At each site the compiler supplied a left shift and an unsigned right shift, both by 16. The hot path now sets `ra` to 65,535 once, then uses a stock RV32IM `and` at each site. Each site executed 800 times. Comparing the two Spike commit traces matched the ordered results of all 6,400 extractions, and independently checking each new source value reproduced the committed AND result. The two mask-initialization instructions executed 800 times each. Retirements fell by exactly 4,800, from 1,142,574 to 1,137,774. [Pinned source, linked images and per-site value hashes](wikisort-mask.json) · [Original library provenance](../cubic/source-rewrite.md)

The register reuse applies to this compiler’s exact assembly. On normal ABI entry, line 16 saves the return address in `60(sp)` before the first branch at line 21. Every incoming edge to the hot region enters at `.L99`, by fallthrough or via branches on lines 57, 259 and 391. Its `.L104` detour rejoins at `.L31` without a call. All eight extractions complete before the region can call another function. The common epilogue restores the saved return address at line 281 before the only return at line 289. The script checks the source digest, packaged member and linked control image before measuring. [Rewriter and trace checker](../../../scripts/pace-research/wikisort_mask.py)

**Build decision.** Preserve the software edit as the WikiSort baseline before requesting the low-halfword singleton. On the preceding binary its 16 finder sites project 176,000 cycles saved under the existing five-cycle PCPI model. Implementing just the eight multiply sites in custom hardware would project 70,400 saved cycles, below the 78,400 actually saved in software at those sites. The earlier trace also counted 9,600 low-halfword executions in division. If all survive on the new binary and can be legally rewritten, an additional singleton there projects 105,600 saved cycles and would tolerate only a 1.572% clock loss. The historical +49 LUT4 implementation retained 95.527% of its matched stock clock. Transferring that ratio as a sensitivity check gives 0.971× over the new software. No division-member rewrite or WikiSort custom-core clock was measured here. [Finder and placement](../../../hw/engine/results/placeability.csv) · [Historical core receipt](../../../hw/engine/results/builds/97f20cdf7631.json)

The follow-up division experiment verified the eight remaining sites and supersedes this projection. Together the two stock-software masks save 196,000 cycles. [Measured division transfer](wikisort-divmask.md)

## Reproduce

Use the edited application's assembly directory from the earlier WikiSort replay and the `muldf3.s` built from pinned GCC source in the Cubic library replay. Use the stock PACE `Vcore_top` and the retained Spike tool with its device-tree compiler on PATH. The run verifies both the marked control's complete flat image and all archived counters from the edited WikiSort baseline. Both independently linked Spike images must match their PicoRV32 images outside the four startup bytes. Each simulation and log check runs serially. The paired run used one allocated CPU for 43.04 seconds elapsed, 40.98 seconds user and 0.84 seconds system. [WikiSort application assembly](wikisort-after-software.md) · [Soft-float member build](../cubic/source-rewrite.md)

```sh
work=$(mktemp -d)
env -i PATH="$cross_bin:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout 160 "$py" -B scripts/pace-research/wikisort_mask.py \
  --prefix "$cross_bin/riscv-none-elf-" --application "$wiki_work/software_only" \
  --member "$cubic_work/muldf3.s" --simulator "$stock/Vcore_top" \
  --spike "$spike_build/spike" --work "$work" > "$work/result.json"
cmp "$work/result.json" results/cpu-node-pace/software/wikisort-mask.json
```
