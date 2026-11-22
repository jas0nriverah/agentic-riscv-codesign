# All 16 WikiSort low-halfword sites run faster in stock software

WikiSort now takes **6,601,371 stock PicoRV32 cycles**, down from 6,916,129 on its original software. The two library edits and the earlier stack-pair deletion together deliver **1.04768×** at zero added LUT4. The library edits alone save **196,000 cycles** over the stack-only baseline. All 16 sites for the edited program’s first finder formula had previously received zero credit because the application assembly rewriter could not see either library member. [Division experiment](wikisort-divmask.json) · [Multiply experiment](wikisort-mask.json) · [Finder and stock results](wikisort-after-software.json)

| Verified stock firmware | Timed cycles | Timed retirements | Cycles saved from preceding row |
|---|---:|---:|---:|
| Original WikiSort | 6,916,129 | 1,182,160 | — |
| Remove redundant stack pair | 6,797,371 | 1,142,574 | 118,758 |
| Also use a shared mask in eight multiply sites | 6,718,971 | 1,137,774 | 78,400 |
| Also use a shared mask in eight divide sites | **6,601,371** | **1,130,574** | **117,600** |

The division change reuses a single 65,535 mask across eight compiler-generated shift pairs. Its hot path executes 1,200 times in the timed window. The paired Spike traces matched all 9,600 ordered results at these sites and all 6,400 results at the eight previously edited multiply sites. For each new AND the checker separately verified the instruction encoding, source register value, mask value and committed result. The division change removed 9,600 shift instructions and added 2,400 instructions to initialize the mask, giving exactly the measured reduction of 7,200 retirements. Both firmware images passed WikiSort’s output verifier on the retained stock PicoRV32 simulator and on Spike. The labeled division control matched the previous multiply-masked flat binary byte for byte. [Per-site values, binary hashes and stock counters](wikisort-divmask.json)

**Hardware decision.** Skip the dedicated low-halfword singleton for these WikiSort sites. Even granting all 16 legal custom placements on the stack-only binary, the existing five-cycle PCPI model projects 176,000 cycles saved at stock clock. The simulator measured 196,000 saved with stock AND instructions on the same 16 sites. A custom build limited to these substitutions would need to reverse a projected 20,000-cycle deficit before accounting for any clock loss. This comparison covers this compiler, firmware, PicoRV32 shift configuration and the existing singleton interface. [Five-cycle PCPI assumptions and original placement](wikisort-mask.md)

## Division source and register safety

Building pinned GCC 15.2.0 `divdf3.c` with the multiply member’s ordinary flags produced 2,308 bytes of function text. Adding `-fPIC` reproduced **all 2,312 bytes** of the packaged division function. The script checks the packaged archive member, the shared soft-float header hashes, both function sections, the resulting assembly hash and the full linked control image. This matters because compilation without `-fPIC` also changes register allocation in the hot path. [Pinned GCC source](https://raw.githubusercontent.com/gcc-mirror/gcc/5115c7e447fc07457443df874bf57840e8316d5f/libgcc/soft-fp/divdf3.c) · [Source and object hashes](wikisort-divmask.json)

In the checked compiler assembly `__divdf3` saves `ra` at line 16. The hot path enters at `.L18` by direct branch or through the function’s bounded, 16-entry local jump table. Initializing the mask immediately after that label covers both entrances. The control-flow check follows the table’s six distinct destinations, both branches of every conditional, all direct jumps and the fallthrough after each call, treating a call as clobbering `ra`. It checks that the original return address is saved before the mask is installed, that the mask reaches every edited site, and that the original return address reaches all three returns. Its scope is normal ABI entry into the pinned GCC function. Moving initialization past the first extraction or ahead of the return-address save fails the check. [Control-flow and dynamic checks](../../../scripts/pace-research/wikisort_mask.py)

## Reproduce

Set the tool and scratch paths as in the multiply-mask run. The `headers` directory is the pinned source bundle from the Cubic library reproduction, containing `soft-fp.h`, `double.h` and their dependencies. This run took 64.66 seconds elapsed, 62.34 seconds user and 0.97 seconds system on one allocated CPU. It used the existing stock simulator and Spike. [Multiply baseline and environment](wikisort-mask.md)

```sh
work=$(mktemp -d)
curl -fsSL 'https://raw.githubusercontent.com/gcc-mirror/gcc/5115c7e447fc07457443df874bf57840e8316d5f/libgcc/soft-fp/divdf3.c' -o "$work/divdf3.c"
env -i PATH="$cross_bin:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout 160 "$py" -B scripts/pace-research/wikisort_mask.py \
  --prefix "$cross_bin/riscv-none-elf-" --application "$wiki_work/software_only" \
  --member "$cubic_work/muldf3.s" --division-source "$work/divdf3.c" \
  --headers "$cubic_work/source" --simulator "$stock/Vcore_top" \
  --spike "$spike_build/spike" --work "$work" > "$work/result.json"
cmp "$work/result.json" results/cpu-node-pace/software/wikisort-divmask.json
```
