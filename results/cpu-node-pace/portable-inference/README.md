# Linux descriptor compatibility

**Building Linux Yosys from the release extractor's original source revision reproduced all 15 control vectors.** Every one of their 336 columns matched, including all 217 selected by the forests. All 45 predictions across the base, coverage and scoped policies matched exactly. Using the newer October suite gave the control results below. Both Linux tools returned the same full vector on Sum1, whose release-platform vector is unavailable. Their base and scoped estimates are 34.86 isolated LUT4. The constructive implementation uses 32 LUT4 and the measured complete CPU costs +79 LUT4. These quantities serve different decisions. [Exact-source results and reproduction](exact-source/README.md) · [Constructive estimate](../affine-area/README.md)

The Linux extractor produced identical full 336-column and selected 217-column vectors for **2 of 15 controls** on the frozen panel. Exact isolated-area points reproduced for 3 controls with the base forest, 4 with the coverage forest, and 2 with the scoped policy. The largest changes reached 27.17, 27.44, and 27.17 LUT4, respectively. The same subtraction and arithmetic-shift formula produced the largest movement in all three. The result argues against substituting this extractor for the release extractor. [Frozen protocol](protocol.json) · [Per-formula comparison](comparison.json)

The panel included 14 fixed-index records from four archived feature sets and the original SHA-256 fragment. The fragment and a wiring control had exact vector and point matches. Across the 15 controls, the archive vectors of four formulas match some selected-217 base-fitting vector, compared with two Linux vectors. Linux and release Yosys differ in version, build, and platform. The comparison establishes descriptor drift without attributing it to a specific implementation difference.

Sum1 has no exact formula in the searched release cache or in the base fitting set. Its Linux selected vector matches no base fitting vector. The Linux-only base and scoped point is **34.86 isolated LUT4**, and the coverage point is **33.95 isolated LUT4**. These uncalibrated diagnostic points lack a matched release-tool comparison. The same scoped formula routing operates on both feature sets. The panel provides neither new isolated labels nor evidence of portability on unseen workloads. [Retained Linux descriptors](descriptors.json)

## Replay

Use the exact packages in `requirements-research.txt`, with a compatible Python interpreter and one CPU from the allocation. The native run used the existing OSS CAD Suite 2026-10-19 installation and one Yosys worker. The separate Linux pin covers the wrapper, executable, bundled dynamic loader, shared libraries, and `share/yosys` files. The existing extractor checks the Linux pin on cold cache misses, validates generic graph primitives, and uses no ABC or target technology mapping. The comparison loads the release models with their normal artifact, metadata, source, numerical environment, and fitted-weight checks.

Recompute the comparison from the retained descriptors:

```sh
result=results/cpu-node-pace/portable-inference
taskset -c "$cpu" "$research_python" scripts/pace-research/portable_descriptors.py \
  --replay --descriptors "$result/descriptors.json" | cmp - "$result/comparison.json"
```

For a fresh diagnostic extraction, pass the independently pinned Linux CAD Suite and a new output path:

```sh
taskset -c "$cpu" "$research_python" scripts/pace-research/portable_descriptors.py \
  --cad "$cad" --descriptors "$work/linux-descriptors.json" > "$work/comparison.json"
```

Compare fresh vector values and points. The extractor embeds timing and paths in some raw manifests, so their byte hashes may differ on another cold run. No new mapping, routing, calibration, or fitting was performed.

## Exact release cache

The exact resolver verifies archived tool-context keys and all 336 columns before serving a row. It joins canonical formula text to the workload-specific candidate ID, preserves request order, and rejects repeated request IDs. Any missing descriptor or disagreement between archived vectors rejects the request. The resolver emits the format accepted by the normal predictor's explicit feature input.

| Workload | Archived placement coverage | Executed archive coverage | Original finder coverage | Extended finder coverage | Frozen base replay |
|---|---:|---:|---:|---:|---|
| SHA-256 | 67/67 | 57/57 | 67/67 | 67/75 | Fragment vector exactly reproduced, 32 isolated LUT4 |
| PicoJPEG | 123/123 | 100/100 | 123/125 | 123/125 | All 123 prediction rows and both picks reproduced |
| SGLIB combined | 20/20 | 20/20 | 20/23 | 20/23 | All 20 prediction rows and both picks reproduced |

The PicoJPEG and SGLIB matrices match the original serialized input SHA-256s. Resolving the newer SHA-256 pair stops on Sum1 before emitting a matrix. A fragment-only request works. This improves verification for existing cache hits and leaves the candidate decisions unchanged. The audit covers the archived placement pools and the frozen SHA-256 pair. [Exact cache audit](exact-cache.json)

Each of the six full inventories matched its archived PACE digest when replayed from the retained stock ELF and ROI PCs. All eight new SHA-256 formulas miss the release cache. The PicoJPEG and SGLIB finder inventories were byte-identical before and after extension and contain two and three misses, respectively. The audit lists the 13 distinct misses and the digests used to verify each input.

The independent affine bound constructs each of the eight new SHA-256 formulas in **32 isolated LUT4**. Their bounds tie, so this signal alone cannot rank them. The analysis abstains on both PicoJPEG misses and all three SGLIB misses. The audit records the bound or abstention for every miss. Frozen model estimates remain unavailable for these formulas, and strict feature resolution still rejects requests that contain them. [Constructive bound and its scope](../affine-area/README.md)

```sh
"$research_python" scripts/pace-research/exact_cache.py \
  --candidates "$work/candidates.json" > "$work/features.json"
"$research_python" scripts/predict.py --model base \
  --candidates "$work/candidates.json" --features "$work/features.json" \
  --output "$work/predictions.json"
"$research_python" scripts/pace-research/exact_cache.py --audit --inventories "$work/inventories" \
  | cmp - results/cpu-node-pace/portable-inference/exact-cache.json
```

Create the scratch inventories for that final command using the PACE scratch root from the SHA-256 measurement and the pinned xPack objdump:

```sh
taskset -c "$cpu" "$research_python" scripts/pace-research/exact_cache.py \
  --replay-stock "$pace_scratch" --objdump "${RISCV_PREFIX}objdump" \
  --inventories "$work/inventories"
```
