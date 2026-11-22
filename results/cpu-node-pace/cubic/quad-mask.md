# Cubic’s quadruple-precision multiplier removes most remaining low-halfword hardware headroom

One further stock software change reduced Cubic from **43,959,272 to 43,371,272 cycles**, saving **588,000 cycles** at zero added LUT4. The new result is **1.03970×** over the original 45,093,132-cycle firmware. On the preceding software baseline, 41 untouched low-halfword sites in six library members accounted for 66,610 timed executions. The quadruple-precision multiplier, `__multf3`, accounted for 48,000 executions across 24 sites. Replacing exactly those shift pairs with AND instructions in software saved 60,000 more cycles than the existing singleton projected for the same subset. [Paired measurements and site inventories](quad-mask.json) · [Prior two-member software baseline](mask-transfer.md)

| Stock software | Remaining original sites | Remaining executions | Maximum modeled cycles a dedicated low-halfword singleton could save | Maximum tolerable clock loss |
|---|---:|---:|---:|---:|
| Double-precision multiply and divide masks | 41 | 66,610 | 732,710 | 1.667% |
| Also mask the quadruple-precision multiply | **17** | **18,610** | **204,710** | **0.472%** |

**Build decision.** Keep the new stock software. On its five remaining library members even perfect placement of the original low-halfword singleton would give at most **1.00474×** under the existing cycle model, at stock clock. Applying the earlier EDN core’s 95.527% clock ratio for sensitivity gives **0.95980×**. A new route could yield a different clock. This bound grants every remaining archived shift pair an 11-cycle saving and compares each program against its own measured stock window. It applies to the archived low-halfword inventory. A new discovery campaign could propose different operations. [Historical clock and PCPI model](library-object-identity.md)

Both scans resolve each archived pair by its linked symbol and offset, check both instruction words against the pinned original image, and count both PCs in the new timed Spike trace. The 17 surviving sites are ten in `__divtf3` (14,250 executions), two in `__subtf3` (2,220), one in `__trunctfdf2` (1,280), two in `__addtf3` (800) and two in `__letf2` (60). Each retained exactly its earlier count after the quad-multiply edit. [Before-and-after site receipts](quad-mask.json)

Compiling pinned GCC `multf3.c` with `-fPIC` reproduced all 5,132 bytes of the packaged function text. The labeled control reproduced the prior optimized Cubic image byte for byte. In the central arithmetic region 22 sites reuse one mask held in the saved return-address register. A control-flow walk checked all paths from ABI entry, treating calls as clobbering the register and checking restore before return. Two early sites instead materialize 65,535 in their dead destination register, distinct from the input, before the AND. One precedes the return-address spill. Each of the 24 sites executed 2,000 times. The three two-instruction initializations per hot invocation account for 12,000 retirements, yielding exactly 36,000 fewer instructions from 48,000 replacements. [Pinned GCC source](https://raw.githubusercontent.com/gcc-mirror/gcc/5115c7e447fc07457443df874bf57840e8316d5f/libgcc/soft-fp/multf3.c) · [Implementation](../../../scripts/pace-research/cubic_remaining_masks.py)

Both firmware images passed Cubic’s verifier on the existing stock PicoRV32 simulator and Spike. The Spike traces matched all 48,000 ordered quad-multiply results by site and all 92,560 prior double-precision results. On each AND the checker verified the original input, the mask register value, the committed result and the instruction encoding. Total stock CPU and Spike retirements matched for both windows. The serial measurement took 95.11 seconds elapsed on one allocated CPU (92.40 seconds user, 1.54 seconds system), followed by 4.89 seconds to replay the final trace inventory (4.75 seconds user, 0.10 seconds system). [Execution, inputs and firmware hashes](quad-mask.json)

## Reproduce

Use the previously documented Cubic toolchain, stock simulator, application assembly and GCC header bundle. Put `multf3.c` and `quad.h` from GCC revision `5115c7e447fc07457443df874bf57840e8316d5f` in the directory supplied to `--quad`. The runner verifies both source hashes and the packaged member. [Prior environment](mask-transfer.md) · [GCC quad header](https://raw.githubusercontent.com/gcc-mirror/gcc/5115c7e447fc07457443df874bf57840e8316d5f/libgcc/soft-fp/quad.h)

```sh
work=$(mktemp -d)
env -i PATH="$cross_bin:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" \
  taskset -c "$cpu" timeout 290 "$py" -B scripts/pace-research/cubic_remaining_masks.py \
  --prefix "$cross_bin/riscv-none-elf-" --application "$cubic_application" \
  --member "$cubic_library/muldf3.s" --division-source "$gcc_source/libgcc/soft-fp/divdf3.c" \
  --headers "$cubic_library/source" --quad "$gcc_source/libgcc/soft-fp" \
  --simulator "$stock/Vcore_top" --spike "$spike_build/spike" --work "$work" > "$work/result.json"
cmp "$work/result.json" results/cpu-node-pace/cubic/quad-mask.json
```
