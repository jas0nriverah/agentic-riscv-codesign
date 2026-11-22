#!/usr/bin/env bash
# From the repository root, pass a new directory to hold the offline replay.
set -euo pipefail
out=${1:?supply a new output directory}
bundle=results/cpu-node-pace/hard-carry
scripts=scripts/pace-research
mkdir "$out"
(cd "$bundle" && sha256sum -c SHA256SUMS)
mkdir "$out/raw"
tar -xJf "$bundle/raw-evidence.tar.xz" -C "$out/raw"
sha=$(sha256sum "$out/raw/receipt.json" | cut -d' ' -f1)
python "$scripts/verify_hard_carry.py" "$out/raw" > "$out/validation.json"
python "$scripts/verify_hard_carry.py" --physical-only "$out/raw" > "$out/physical.json"
python "$scripts/shared_carry_policy.py" --evidence "$out/raw" --receipt-sha256 "$sha" > "$out/policy-decisions.json"
h264_sha=$(sha256sum "$bundle/h264-replay.json" | cut -d' ' -f1)
python "$scripts/shared_carry_policy.py" --evidence "$out/raw" --receipt-sha256 "$sha" \
  --compare-outcomes --h264-replay "$bundle/h264-replay.json" "$h264_sha" > "$out/policy-outcomes.json"
for name in validation physical policy-decisions policy-outcomes; do
    cmp "$bundle/$name.json" "$out/$name.json"
done
