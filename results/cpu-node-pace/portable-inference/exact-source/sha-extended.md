# Exact-source Linux descriptors on the full SHA-256 inventory

The separate Linux Yosys build reproduced **67 of 67** archived full 336-column vectors and selected 217-column vectors. The frozen base, coverage, and scoped policies reproduced every isolated LUT4 point exactly on those 67 formulas. This test used all 75 candidates in the hash-matched SHA-256 extended finder inventory, in its recorded order. SHA-256 had already informed the experimental search. [Frozen protocol](sha-extended-protocol.json) · [Per-candidate receipt](sha-extended-comparison.json)

Eight formulas lack an original release vector or point. The Linux diagnostic supplied an isolated point for each. Sum1 and Sum0 tie at **34.8633 LUT4** for base and scoped and **33.9533 LUT4** for coverage. The six other Linux-only base and scoped points span **32.16–34.39 LUT4**. These are uncalibrated estimates. The result establishes parity on the observed archive overlap and leaves original-platform parity for the eight cache misses unresolved.

The Linux executable, its linked libraries, and installed Yosys data passed the build receipt checks before and after extraction. The first attempt stopped in preflight on a search-path check. A second completed extraction but stopped before comparisons because the generic extractor omits workload IDs. The final run joined the verified IDs after checking the exact returned formula order. The two failure reasons are retained separately. [Linux build receipt](build.json) · [Attempt receipt](sha-extended-attempts.json)

## Reproduction

Supply the source-built Linux install tree from the build receipt, the verified SHA extended inventory from the [exact cache reproduction](../README.md#exact-release-cache), and the frozen Python environment. The PACE run used CPU 8 with one worker and a 300-second timeout. Set `cpu` to one allowed CPU for replay.

```sh
taskset -c "$cpu" timeout -k 3 300 "$research_python" scripts/pace-research/exact_source_sha.py \
  --inventory "$work/inventories/nettle-sha256-extended.json" \
  --cad "$exact_source_install" > "$work/sha-extended-comparison.json"
```

The recorded library search path is under `observed_runtime_environment`. The executable and resolved file hashes establish the Linux tool identity. No target maps, model fitting, or changes to the deployed tool pin were made.
