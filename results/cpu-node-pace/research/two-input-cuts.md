# Two-input instruction cuts on three stock workloads

The bounded two-input search did not change the first-ranked singleton on any of the three workloads. It recovered 51 additional formulas, with 48 on SHA-256 and three on SGLIB. PicoJPEG returned no formulas outside the comparison pool. These results do not justify changing the first-pick rule for this study. [Frozen protocol](two-input-protocol.json)

| Workload | First pick in both pools | First-pick estimated cycles saved | Added formulas / sites | Best added estimated cycles saved | First-pick estimated speedup at stock clock |
|---|---|---:|---:|---:|---:|
| SHA-256 | Full Sum1, 11 operations | 4,073,600 | 48 / 421 | 2,188,800 | 1.25141× |
| PicoJPEG | `srli(mul(in0,in1),8)`, 2 operations | 2,644,992 | 0 / 0 | — | 1.16312× |
| SGLIB | `add(in0,slli(in1,2))`, 2 operations | 306,240 | 3 / 3 | 278,400 | 1.03009× |

The baseline combined all finder-legal candidates of at most five operations with unary candidates of at most 11 operations. Both pools used the same stock PC stream and cycle model, with greedy PC-disjoint placement within each singleton formula. The linked binaries and traces matched the previously recorded SHA-256, PicoJPEG and SGLIB hashes. The estimated speedups use stock clock and assume the stock finder sites can be rewritten. The experiment measured no additional placement, integrated area, routed clock or modified-core speedup. PicoJPEG's first pick contains a multiply, and its integrated area was outside this comparison. [SHA-256 receipt](two-input-nettle-sha256.json) · [PicoJPEG receipt](two-input-picojpeg.json) · [SGLIB receipt](two-input-sglib-combined.json)

With the existing clock cap, the best added SHA-256 formula tops out at a modeled **1.12101×** at stock clock. It could only outrank the incumbent's cycle estimate if the incumbent retained below **89.58%** of stock clock, assuming the added formula retained the full clock. SGLIB's best addition tops out at a modeled **1.02728×**, with the corresponding incumbent clock threshold about **99.73%**. These thresholds isolate the role of clock degradation under the projected cycle counts. They do not establish a budget fit or a routed win.

| Workload | Eligible roots | States evaluated | Roots hitting cap with queued work | Queued states left | Recovered exhaustive two-input sites of size ≤5 |
|---|---:|---:|---:|---:|---:|
| SHA-256 | 1,364 | 117,754 | 886 | 192,947 | 660 / 660 |
| PicoJPEG | 910 | 5,204 | 19 | 1,726 | 168 / 168 |
| SGLIB | 282 | 459 | 0 | 0 | 30 / 30 |

The search follows reaching definitions backward from each executed root. It expands distinct instruction sets in breadth-first order and checks the original finder rules at any set with exactly two incoming definitions. The queue stops at 128 evaluated states per root. A truncation leaves both queued states and any descendants they would have produced unexplored. The size-five control had no unexpected sites. The cap materially limits the larger SHA-256 search, so its unchanged first pick does not rule out a better undiscovered cut at size 11. The workloads were already exposed to project development. [Search implementation](../../../scripts/pace-research/two_input_cuts.py)

## Reproduce

Use the pinned xPack `objdump` and `objcopy` paths. Pass the stock ELF and flat binary built with matching inputs, plus the corresponding raw little-endian stock PC stream. The diagnostic verifies the binary against both the ELF and archived reference. Set `benchmark` to `nettle-sha256`, `picojpeg` or `sglib-combined`.

```sh
python3 -B scripts/pace-research/two_input_cuts.py self-test
taskset -c 5 timeout 90 python3 -B scripts/pace-research/two_input_cuts.py measure \
  "$benchmark" "$stock_elf" "$stock_bin" "$raw_pcs" \
  --objdump "${cross_prefix}objdump" --objcopy "${cross_prefix}objcopy"
```

The self-test compares against exhaustive search on 103 finite small-block cases, including an arithmetic DAG with a shared producer, a live-out intermediate, and overwritten reaching definitions. It separately exercises the truncation cap.
