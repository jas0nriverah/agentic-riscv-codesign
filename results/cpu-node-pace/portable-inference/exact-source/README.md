# Exact-source Yosys on the PACE CPU node

Building Yosys on Linux from the original release extractor's Git revision recovered exact agreement on the 15 fixed controls. Source revision, compiler, build configuration and libraries vary together between the two Linux installations. The experiment establishes which installation worked on this panel. It does not isolate the cause of every changed descriptor. [Frozen panel and criteria](protocol.json) · [Upstream source revision](https://github.com/YosysHQ/yosys/commit/143eb14f9cc55d6f8927e68523b0c9d2166ed02c)

| Linux installation | Exact full vectors | Exact selected vectors | Exact base / coverage / scoped area predictions |
|---|---:|---:|---:|
| October OSS CAD Suite, revision `af9f71e51` | 2/15 | 2/15 | 3 / 4 / 2 of 15 |
| Local GCC build, revision `143eb14f9` | 15/15 | 15/15 | 15 / 15 / 15 of 15 |

Both installations gave Sum1 identical vectors and isolated-area points of 34.86 LUT4 for base and scoped, and 33.95 LUT4 for coverage. Sum1 has no archived original vector and no independently measured isolated LUT count. Its archived hardware result measures the whole CPU. The model loader, original release tool pin, and deployed model weights retain their existing checks. [All control vectors and points](comparison.json) · [October comparison](../comparison.json)

The follow-up covered all 75 fixed SHA candidates. All 67 archived vectors and all 201 model outputs on those vectors matched exactly. The other eight have independently pinned Linux estimates only. Sum1 and Sum0 tied at 34.86 LUT4 under the base model. [Full workload and preflight failures](sha-extended.md)

## Score a new candidate list

The research command accepts an ordered array of `benchmark`, `candidate_id` and canonical `formula`. It uses a verified release vector where available and invokes the Linux extractor once per distinct missing formula. Every result names its descriptor source. A Linux-only result has a null release reference. The frozen SHA pair used the release cache for the fragment (32.0 isolated LUT4) and one cold extraction for Sum1 (34.86). [Example request](mixed-sha-request.json) · [Example output](mixed-sha-diagnostic.json)

```sh
taskset -c "$cpu" timeout 300 "$research_python" scripts/pace-research/exact_source_sha.py \
  --candidates "$candidates" --cad "$exact_source_install" > "$work/diagnostic.json"
```

## CPU cost and reproduction

The source build in free ICE allocation 7241215 used two Xeon CPU cores for 1,811.92 s elapsed and 3,544.42 worker CPU seconds. The subsequent cold one-worker extraction and comparison on 15 controls plus Sum1 took 11.36 s elapsed and 10.37 user-plus-system CPU seconds. That command includes verifying the software and cache, model loading and inference. Neither step created hardware labels. [Source, configuration, dependency hashes and time limits](build.json)

The exact executable and its data directory are preserved outside Git on PACE in `generated/pace-tools/descriptor-yosys-143eb14f9-linux-x86_64.tar.gz` (22,817,769 bytes). It contains both pinned executables (Yosys and its companion ABC), the Yosys data, and their licenses. The first packaging attempt omitted ABC and correctly failed the pin check before extraction. It uses the PACE shared libraries listed in the build receipt. Other checkouts can replay from the committed descriptors. The source-build recipe in the receipt can produce a different executable digest at a different prefix or build date. Such a build needs its own provenance and validation.

```sh
panel=results/cpu-node-pace/portable-inference/exact-source
taskset -c "$cpu" "$research_python" scripts/pace-research/portable_descriptors.py \
  --exact-source --replay --descriptors "$panel/descriptors.json" | cmp - "$panel/comparison.json"

archive=generated/pace-tools/descriptor-yosys-143eb14f9-linux-x86_64.tar.gz
printf '%s  %s\n' 2cf0f04cd79ef9840a3862305fb400a2afbda3dab794248464b133ef874ef3e7 "$archive" | sha256sum -c -
work=$(mktemp -d)
tar -xzf "$archive" -C "$work"
taskset -c "$cpu" timeout 240 "$research_python" scripts/pace-research/portable_descriptors.py \
  --exact-source --cad "$work" --descriptors "$work/descriptors.json" > "$work/comparison.json"
```

The first command replays the retained result byte for byte. A fresh extraction after restoring the PACE archive to a different directory reproduced all 16 vector hashes and model outputs. For a fresh extraction compare the per-formula vector hashes and model points. Raw cache manifests can embed temporary paths.
